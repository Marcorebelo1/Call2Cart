"""One local approval tool; no browsing, agent logic or shared Python objects."""

import ipaddress
import os
from urllib.parse import urlsplit

import httpx
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from approvals import APPROVAL_TRANSPORT_SECONDS, CartProposal


# Approval only authorises: the cart is unchanged until the agent acts on the page.
NEXT_STEPS = {
    "approved": "Nothing has changed yet. Now perform this exact operation on the store page (click the controls), "
                "then read the cart to verify the product and quantity.",
    "rejected": "Do not perform this operation. Continue with the remaining items, if any.",
    "expired": "Do not perform this operation. Continue with the remaining items, if any.",
    "cancelled": "Stop the task without further cart changes.",
}


REPEAT_WARNING = ("This exact operation was already approved earlier in this task and may already be in the cart. "
                  "Read the cart first and only click if the quantity is still missing. ")


def approval_server() -> FastMCP:
    server = FastMCP("Call2Cart approvals")

    @server.tool(timeout=APPROVAL_TRANSPORT_SECONDS,
                 annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False})
    async def cart_request_approval(proposal: CartProposal) -> dict:
        """Pede confirmação humana de UMA operação lógica antes de alterar o carrinho.

        Usa o produto efetivamente escolhido e só dados observados. add.quantity é
        o número a acrescentar; set_quantity.quantity é o total final; em remove,
        quantity omitida remove a linha, ou indica unidades a retirar. clear esvazia
        o carrinho. total_price é o preço total da quantidade proposta; unit_price
        é o preço por unidade de medida indicada em unit. Preços, embalagem, URL e substituição são opcionais.
        Preços são números com ponto decimal (6.99), sem símbolo de moeda; a moeda vai em currency (EUR).
        product_url é o URL absoluto observado (https://...), nunca um caminho relativo.
        Aguarda até cinco minutos. Só approved autoriza esta proposta exata uma vez;
        rejected/expired não autorizam execução. Continua outros artigos após rejeição.
        cancelled termina a tarefa. A sessão é associada pelo serviço, não pelo modelo.
        """
        url = os.environ.get("CALL2CART_APPROVAL_URL", "")
        token = os.environ.get("CALL2CART_APPROVAL_TOKEN", "")
        if not url or not token:
            raise ToolError("Não existe serviço de aprovação configurado. Nenhuma alteração está autorizada.")
        try:
            parsed = urlsplit(url)
            local = parsed.scheme == "http" and ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            local = False
        if not local or parsed.username or parsed.password:
            raise ToolError("O serviço de aprovação tem de usar HTTP local em loopback.")
        try:
            async with httpx.AsyncClient(timeout=APPROVAL_TRANSPORT_SECONDS - 10, trust_env=False,
                                         follow_redirects=False) as client:
                response = await client.post(url, headers={"Authorization": "Bearer " + token},
                                             json=proposal.model_dump(mode="json"))
            if response.status_code == 410:
                return {"approval_id": None, "decision": "cancelled", "next_step": NEXT_STEPS["cancelled"]}
            response.raise_for_status()
            result = response.json()
            if result.get("decision") not in {"approved", "rejected", "expired", "cancelled"}:
                raise ValueError("Invalid decision")
            step = NEXT_STEPS[result["decision"]]
            if result.get("decision") == "approved" and result.get("repeats_approved"):
                step = REPEAT_WARNING + step
            return {**result, "next_step": step}
        except (httpx.HTTPError, ValueError):
            raise ToolError("O serviço de aprovação não respondeu corretamente. Nenhuma alteração está autorizada.") from None

    return server
