# The manifest describes the module to Odoo: its name, what other modules it
# needs, and which data files (views, templates) to load when it is installed
# or upgraded. Odoo reads this dictionary; it is not executed as normal code.
{
    # Name shown in the Apps menu.
    'name': 'IT Product Comparison',

    # Version: the first part (18.0) is the Odoo version, the rest
    # (1.0.0) is the version of this module.
    'version': '18.0.1.0.0',

    # Group in which the module is listed in the Apps menu.
    'category': 'Website',

    # One-line summary shown under the name in the Apps menu.
    'summary': 'Compare IT products using technical specifications',

    # Longer text shown on the module's information page.
    'description': """
        IT Product Comparison
        =====================

        Compare computers and IT products using their
        technical specifications, prices and features.
    """,

    # Who wrote the module.
    'author': 'IT Store',

    # Software licence of the module (LGPL-3 is the usual Odoo community one).
    'license': 'LGPL-3',

    # Modules that must be installed before this one. Odoo installs them
    # automatically and loads them first, so we can extend their code.
    'depends': [
        # base: the core of Odoo (users, companies, the model system).
        'base',
        # product: defines the "product.template" model that we add
        # technical specification fields to.
        'product',
        # website: the public website, its page layout and the website
        # filters we use to show only products of the current website.
        'website',
        # website_sale: the online shop. We add a section to its product
        # page and use its "published" flag and shop categories.
        'website_sale',
    ],

    # Data files loaded at install/upgrade, in this order.
    'data': [
        # Adds a "Technical Specifications" tab to the product form (back office).
        'views/product_template_views.xml',
        # The public /it-compare page (comparison table and chooser).
        'views/compare_templates.xml',
        # Adds the "Compare with" section to the shop product page.
        'views/product_templates.xml',
    ],

    # The module can be installed.
    'installable': True,

    # True: shown as a main application in the Apps menu (not only as a
    # technical add-on).
    'application': True,
}
