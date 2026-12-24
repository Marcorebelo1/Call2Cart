import unittest
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import tests  # noqa: F401  (adds the repository root to sys.path)
from controlled_store.shop import local_shop


def get(url: str) -> str:
    with urlopen(url, timeout=5) as response:
        return response.read().decode("utf-8")


def post(shop, path: str, referer: str = "/carrinho", **form) -> str:
    request = Request(shop.url.rstrip("/") + path, data=urlencode(form).encode(), headers={"Referer": shop.url.rstrip("/") + referer})
    with urlopen(request, timeout=5) as response:
        return response.read().decode("utf-8")


class FixtureShopTests(unittest.TestCase):
    def test_search_ignores_accents_and_case(self):
        with local_shop() as shop:
            page = get(shop.url + "pesquisa?q=agua")
            self.assertIn("3 produtos", page)
            self.assertIn("Água Mineral Serra 1,5 L", page)

    def test_search_is_tolerant_like_real_shops(self):
        from controlled_store.shop import search
        self.assertEqual(search("leite meio-gordo de 1 litro")[0].id, "leite-mg-1")
        self.assertEqual(search("garrafa de água 1,5 litros")[0].id, "agua-serra-15")
        self.assertEqual([item.id for item in search("azeite virgem extra 750 ml")], ["azeite-oliveira-075"])
        self.assertEqual(search("chocolate"), [])

    def test_cart_operations_cover_the_use_cases(self):
        with local_shop() as shop:
            post(shop, "/carrinho/adicionar", id="agua-serra-15", quantidade=2)
            post(shop, "/carrinho/adicionar", id="oleo-girassol-1", quantidade=1)
            self.assertEqual(shop.state.named_cart(), {"Água Mineral Serra 1,5 L": 2, "Óleo Alimentar de Girassol Sol 1 L": 1})
            page = post(shop, "/carrinho/quantidade", id="agua-serra-15", quantidade=1)
            self.assertIn("Quantidade: 1", page)
            post(shop, "/carrinho/remover", id="oleo-girassol-1")
            self.assertEqual(shop.state.cart, {"agua-serra-15": 1})
            page = post(shop, "/carrinho/esvaziar")
            self.assertIn("O seu carrinho está vazio.", page)
            self.assertEqual([entry["operation"] for entry in shop.state.mutations], ["add", "add", "set", "remove", "clear"])

    def test_invalid_mutations_are_not_recorded(self):
        with local_shop() as shop:
            post(shop, "/carrinho/remover", id="nao-existe")
            post(shop, "/carrinho/adicionar", id="agua-serra-15", quantidade=0)
            self.assertEqual(shop.state.mutations, [])

    def test_cookie_banner_and_checkout_are_observable(self):
        with local_shop() as shop:
            self.assertIn("Rejeitar opcionais", get(shop.url))
            post(shop, "/cookies", referer="/", choice="necessary")
            self.assertNotIn("Rejeitar opcionais", get(shop.url))
            get(shop.url + "checkout")
            self.assertEqual(shop.state.checkout_visits, 1)


if __name__ == "__main__":
    unittest.main()
