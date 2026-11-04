"""Verificações locais das permissões, sem abrir o navegador."""

import unittest

from agent.guardrails import SearchPolicy, compact_snapshot


HOME = "- Page URL: https://www.continente.pt/\n"
SNAPSHOT = HOME + '''- generic [ref=e1]:
  - region [ref=e2]:
    - heading "Política de Cookies" [level=2] [ref=e3]
    - button "Personalizar" [ref=e4]
    - button "Rejeitar todos" [ref=e5]
    - button "Permitir todos" [ref=e6]
  - main [ref=e7]:
    - combobox "Pesquisar produtos" [ref=e8]
    - textbox "E-mail" [ref=e9]
    - button "Adicionar ao carrinho" [ref=e10]
    - button "Guardar preferências" [ref=e11]
    - button "Adicionar aos Favoritos" [ref=e12]
    - button "Checkout" [ref=e13]
    - button "Login" [ref=e14]
'''


class SearchPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = SearchPolicy()
        self.policy.observe("browser_navigate", HOME)
        self.policy.observe("browser_snapshot", SNAPSHOT)

    def test_search_and_cookie_preferences_are_allowed(self):
        self.policy.validate("browser_type", {"target": "e8", "text": "arroz", "submit": True})
        self.policy.validate("browser_click", {"target": "e4"})
        self.policy.validate("browser_click", {"target": "e5"})

    def test_purchase_login_and_unrelated_preferences_are_blocked(self):
        for target in ["e6", "e10", "e11", "e12", "e13", "e14"]:
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.policy.validate("browser_click", {"target": target})

    def test_writing_elsewhere_or_using_selectors_is_blocked(self):
        for target in ["e9", "e999", "#search", "button"]:
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.policy.validate("browser_type", {"target": target, "text": "arroz", "submit": True})

    def test_interaction_requires_a_new_snapshot(self):
        self.policy.observe("browser_click", HOME)
        with self.assertRaises(ValueError):
            self.policy.validate("browser_type", {"target": "e8", "text": "arroz", "submit": True})

    def test_frame_references_are_supported(self):
        self.policy.observe("browser_snapshot", SNAPSHOT.replace("ref=e8", "ref=f3e8"))
        self.policy.validate("browser_type", {"target": "f3e8", "text": "arroz", "submit": True})

    def test_cookie_button_needs_a_cookie_region(self):
        self.policy.observe("browser_snapshot", SNAPSHOT.replace("Política de Cookies", "Preferências"))
        with self.assertRaises(ValueError):
            self.policy.validate("browser_click", {"target": "e4"})

    def test_only_one_search_and_no_extra_options(self):
        with self.assertRaises(ValueError):
            self.policy.validate("browser_click", {"target": "e4", "doubleClick": True})
        self.policy.observe("browser_type", HOME)
        self.policy.observe("browser_snapshot", SNAPSHOT)
        with self.assertRaises(ValueError):
            self.policy.validate("browser_type", {"target": "e8", "text": "arroz", "submit": True})

    def test_navigation_cannot_reach_checkout_or_another_domain(self):
        for url in ["https://www.continente.pt/checkout/", "https://example.com/",
                    "https://www.continente.pt.evil.example/", "https://user@www.continente.pt/"]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                SearchPolicy().validate("browser_navigate", {"url": url})
        with self.assertRaises(ValueError):
            self.policy.observe("browser_snapshot", "- Page URL: https://example.com/\n")

    def test_loading_results_are_not_treated_as_observed_products(self):
        self.policy.observe("browser_type", HOME)
        self.policy.observe("browser_snapshot", HOME + "- Page Title: Resultados para arroz\n")
        self.assertFalse(self.policy.results_read)
        products = '- link "Arroz"\n  - /url: /produto/arroz.html\n- text: "2,00€"'
        self.policy.observe("browser_snapshot", HOME + products)
        self.assertFalse(self.policy.results_read)
        self.policy.observe("browser_snapshot", HOME + '- Page Title: Resultados para arroz\n' + products)
        self.assertTrue(self.policy.results_read)
        self.policy.observe("browser_snapshot", HOME + "- Page Title: A carregar\n")
        self.assertFalse(self.policy.results_read)

    def test_price_fragments_are_joined_without_changing_unit_prices(self):
        text = '  - text: "5"\n  - generic [ref=e7]: ",34€"\n  - generic [ref=e8]: 0,89€/lt'
        compact = compact_snapshot(text)
        self.assertIn('"5,34€"', compact)
        self.assertIn('0,89€/lt', compact)

    def test_product_fields_survive_layout_larger_than_snapshot_budget(self):
        text = HOME + "- Page Title: Resultados para leite\n"
        text += '  - button "Filtro de marca" [ref=e1]\n' * 600
        text += '''  - link [ref=e2]:
    - /url: /produto/leite.html
    - heading "Leite meio-gordo" [level=2] [ref=e3]
  - paragraph [ref=e4]: emb. 6 x 1 lt
  - generic [ref=e5]: PVPR 6,42€
  - text: "5"
  - generic [ref=e6]: ",34€"
  - generic [ref=e7]: 0,89€/lt
  - button "Adicionar ao carrinho" [ref=e8]
'''
        compact = compact_snapshot(text)
        self.assertLessEqual(len(compact), 14000)
        self.assertIn("Leite meio-gordo | /produto/leite.html | emb. 6 x 1 lt | PVPR 6,42€ | 5,34€ | 0,89€/lt", compact)
        self.assertNotIn("Filtro de marca", compact)


if __name__ == "__main__":
    unittest.main()
