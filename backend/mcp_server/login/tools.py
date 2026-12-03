"""login_fill e login_ask_person: a credencial chega ao browser sem passar pelo modelo.

The model only names which value goes into which field. The value itself is
asked from the MCP client (the login loop, never the model) through an MCP
elicitation, typed with the upstream Playwright client and checked with
browser_verify_value. Results say "filled" or why not; they never contain the
value, and upstream error texts are not relayed because they can echo it.

Guarantees in code, whatever the model does:
- only on pages of the store's domain (the top page; see same_site);
- the password is typed at most once per login;
- the code is only available after the person sent it (login_ask_person).
"""

import re
from typing import Literal
from urllib.parse import urlsplit

from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError

from approvals import APPROVAL_TRANSPORT_SECONDS


Value = Literal["identifier", "password", "code"]
Kind = Literal["code", "human_check"]
CURRENT_TAB = re.compile(r"\(current\).*?(https?://[^\s)]+)", re.I)
# The MCP client answers these prompts; they name the value, never contain it.
VALUE_PROMPT = "login-value:"
PERSON_PROMPT = "login-person:"


def base_domain(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def same_site(page_url: str, store_url: str) -> bool:
    """The page is the store itself or one of its subdomains (login.store.pt for store.pt).

    The tool sees the address of the top page only: a login form inside an
    iframe of another host is accepted as part of the page around it.
    """
    page, store = base_domain(page_url), base_domain(store_url)
    return bool(page and store) and (page == store or page.endswith("." + store))


def result_text(result) -> str:
    return "\n".join(getattr(part, "text", "") or "" for part in getattr(result, "content", None) or [])


def current_url(text: str) -> str | None:
    match = CURRENT_TAB.search(text)
    return match.group(1) if match else None


class LoginState:
    def __init__(self, store_url: str):
        self.store_url = store_url
        self.password_typed = False


def login_server(browser, store_url: str) -> FastMCP:
    """browser: the upstream Playwright client, used directly with fixed arguments."""
    server = FastMCP("Call2Cart login")
    state = LoginState(store_url)

    async def page_url() -> str | None:
        try:
            result = await browser.call_tool("browser_tabs", {"action": "list"}, raise_on_error=False)
        except Exception:
            return None
        return current_url(result_text(result))

    async def secret(ctx: Context, value: str) -> str:
        answer = await ctx.elicit(VALUE_PROMPT + value, str)
        data = getattr(answer, "data", None)
        if getattr(answer, "action", "") != "accept" or not isinstance(data, str) or not data:
            if value == "code":
                raise ToolError("There is no verification code yet. Call login_ask_person with kind='code' first.")
            raise ToolError(f"The {value} is not configured in the app. Stop and call finish with status 'failed'.")
        return data

    @server.tool(annotations={"destructiveHint": False, "openWorldHint": True})
    async def login_fill(target: str, element: str, value: Value, ctx: Context, submit: bool = False) -> str:
        """Type one of the person's login values into a field, without showing it to you.

        target: the field reference from the latest snapshot (for example "e12" or "f5e16").
        element: the field's name as shown in the snapshot.
        value: "identifier" (email or phone number), "password", or "code" (a verification code
        the person sent after login_ask_person).
        submit: press Enter after filling.
        The values stay hidden: snapshots show them as [IDENTIFIER], [PASSWORD] or [CODE].
        The password can be typed only once per login.
        """
        url = await page_url()
        if not url or not same_site(url, state.store_url):
            raise ToolError("Refused: login values can only be typed on the store's own pages. "
                            "Open the store's login page first.")
        if value == "password" and state.password_typed:
            raise ToolError("Refused: the password was already typed once in this login and is never retried. "
                            "Call finish with the result you observed.")
        text = await secret(ctx, value)
        if value == "password":
            state.password_typed = True
        typed = await browser.call_tool("browser_type", {"target": target, "element": element, "text": text},
                                        raise_on_error=False)
        if typed.is_error:
            raise ToolError("Could not type into this field. Take a new snapshot and check the reference.")
        checked = await browser.call_tool("browser_verify_value", {"type": "textbox", "element": element,
                                                                   "target": target, "value": text},
                                          raise_on_error=False)
        if checked.is_error:
            raise ToolError(f"The {value} did not stay in this field. Take a new snapshot; the field may be a "
                            "different one.")
        message = f"The {value} was typed into {element!r} and confirmed. "
        if submit:
            pressed = await browser.call_tool("browser_press_key", {"key": "Enter"}, raise_on_error=False)
            message += "Enter was pressed. " if not pressed.is_error else "Pressing Enter failed. "
        return message + "Take a snapshot to see the page."

    @server.tool(timeout=APPROVAL_TRANSPORT_SECONDS,
                 annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False})
    async def login_ask_person(kind: Kind, ctx: Context, reason: str = "") -> str:
        """Ask the person for help and wait up to five minutes.

        kind="code": the site sent a verification code (SMS or email); the person types it in the app.
        Then fill it with login_fill(value="code").
        kind="human_check": the page shows a CAPTCHA or "I'm not a robot" check. Never interact with it
        yourself: the person solves it in the browser window on the computer.
        reason: one short sentence about what the page asks for.
        """
        answer = await ctx.elicit(PERSON_PROMPT + kind + ":" + reason[:200], str)
        if getattr(answer, "action", "") != "accept":
            raise ToolError("The person did not answer in time. Call finish with status 'failed'.")
        if kind == "code":
            return "The person sent the code. Fill it with login_fill(value='code'), then submit."
        return "The person says the check is done. Take a snapshot and continue the login."

    return server
