# Automated tests of the module, run by Odoo with:
#   odoo-bin ... -u it_product_comparison --test-enable --test-tags /it_product_comparison
#
# TransactionCase: each test runs inside a database transaction that is
# cancelled (rolled back) at the end, so the products created here are never
# saved in the real database. "self.env" gives access to the models, like
# in normal Odoo code.
# assertEqual / assertTrue / assertFalse / assertIsNone check a result; if
# one check fails, the test is reported as failed.
from odoo.tests.common import TransactionCase


class TestProductTechnicalSpecifications(TransactionCase):
    """Tests of the technical specification fields."""

    # Checks: a product can be created with only a name.
    # Why: many products (cables, mice, ...) have no technical specs, so the
    # new fields must not be required.
    # Expected: the product is created and the spec fields are empty (False).
    def test_technical_specifications_are_optional(self):
        product = self.env['product.template'].create({
            'name': 'Test IT Product',
        })

        self.assertFalse(product.brand)
        self.assertFalse(product.storage_type)
        self.assertFalse(product.operating_system)

    # Checks: every kind of spec field (text, selection, decimal number)
    # saves the value it is given.
    # Why: the comparison page and the chooser read these values.
    # Expected: reading the fields back gives exactly the values written.
    def test_technical_specifications_can_be_stored(self):
        product = self.env['product.template'].create({
            'name': 'Test Laptop',
            'brand': 'Example',
            'model_name': 'Laptop 15',
            'processor': 'Example CPU',
            'ram': '16 GB',
            'storage_capacity': '512 GB',
            'storage_type': 'nvme',
            'graphics_card': 'Example GPU',
            'screen_size': 15.6,
            'screen_resolution': '1920 x 1080',
            'operating_system': 'windows_11',
        })

        self.assertEqual(product.brand, 'Example')
        self.assertEqual(product.model_name, 'Laptop 15')
        self.assertEqual(product.storage_type, 'nvme')
        self.assertEqual(product.operating_system, 'windows_11')
        self.assertEqual(product.screen_size, 15.6)


class TestGuidedChooser(TransactionCase):
    """Tests of the guided chooser ("Not sure which one to pick?")."""

    # Checks: the functions that turn spec text into numbers.
    # Why: the whole scoring depends on reading the values correctly, and
    # on returning None (not a guessed value) when a value is unknown.
    # Expected: sizes in GB (1TB = 1000), CPU levels (i7 = 3, Ryzen 5 = 2,
    # i3 = 1), GPU levels (dedicated = 2, integrated = 1), pixel count of
    # a resolution, and None for empty or unknown values (Apple M3, Adreno).
    def test_spec_parsing(self):
        from odoo.addons.it_product_comparison.models.product_template import (
            cpu_level, gpu_level, parse_size_gb, resolution_pixels,
        )
        self.assertEqual(parse_size_gb('16GB'), 16)
        self.assertEqual(parse_size_gb('512 GB'), 512)
        self.assertEqual(parse_size_gb('1TB'), 1000)
        self.assertIsNone(parse_size_gb(False))
        self.assertEqual(cpu_level('Intel Core i7-1355U'), 3)
        self.assertEqual(cpu_level('AMD Ryzen 5 7530U'), 2)
        self.assertEqual(cpu_level('Intel Core i3'), 1)
        self.assertIsNone(cpu_level('Apple M3'))
        self.assertEqual(gpu_level('NVIDIA GTX 1650'), 2)
        self.assertEqual(gpu_level('Intel Iris Xe'), 1)
        self.assertEqual(gpu_level('AMD Radeon Graphics'), 1)
        self.assertIsNone(gpu_level('Adreno 710'))
        self.assertEqual(resolution_pixels('1920x1080'), 1920 * 1080)

    # Checks: the recommendation with two test laptops, a cheap office one
    # and an expensive gaming one with better specs.
    # Why: it proves that the weights and the budget penalty change the
    # answer in the expected way.
    # Expected:
    # - "gaming": the gaming laptop wins, with 2 or 3 reasons.
    # - "study" with a budget under 2,000 DT: the gaming laptop (3,000 DT)
    #   gets the budget penalty, so the office laptop wins.
    # - an unknown use case gives no recommendation (None).
    def test_recommendation(self):
        Product = self.env['product.template']
        office = Product.create({
            'name': 'Office Laptop', 'list_price': 1800, 'processor': 'Intel Core i5',
            'ram': '8GB', 'storage_capacity': '512GB', 'storage_type': 'ssd',
            'graphics_card': 'Intel UHD',
        })
        gamer = Product.create({
            'name': 'Gaming Laptop', 'list_price': 3000, 'processor': 'Intel Core i7',
            'ram': '16GB', 'storage_capacity': '1TB', 'storage_type': 'ssd',
            'graphics_card': 'RTX 4060',
        })
        # "|" joins two records into one recordset (the compared products)
        products = office | gamer
        result = products._it_recommend('gaming')
        self.assertEqual(result['product'], gamer)
        self.assertTrue(2 <= len(result['reasons']) <= 3)
        # With a small budget the gaming laptop gets a penalty
        result = products._it_recommend('study', 'under-2000')
        self.assertEqual(result['product'], office)
        self.assertTrue(gamer._it_is_over_budget('under-2000'))
        self.assertIsNone(products._it_recommend('unknown'))
