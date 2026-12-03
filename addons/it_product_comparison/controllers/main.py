"""Web controller for the public comparison page /it-compare.

What is a controller in Odoo?
A controller is a Python class whose methods answer web requests. The
@http.route decorator links a URL (here /it-compare) to a method. When a
visitor opens that URL, Odoo calls the method, which reads the URL
parameters, gets data from the database, and returns an HTML page built from
a QWeb template (QWeb is Odoo's HTML template language, see
views/compare_templates.xml).

The page is driven only by URL parameters, for example:
    /it-compare?ids=115,46&use=study&budget=2000-2500
- ids:    the products to compare (2 to 4 product ids)
- use:    answer to "What will you mainly use it for?" (optional)
- budget: answer to "What is your budget?" (optional)
Every button on the page is a normal link to this same URL with different
parameters, so the page works without JavaScript.

All the scoring logic lives in models/product_template.py; this file only
prepares the data that the template needs.
"""
from urllib.parse import urlencode

from odoo import http
from odoo.http import request

# The lists of possible answers are defined once, in the model file, and
# reused here to check the URL parameters and to build the buttons.
from odoo.addons.it_product_comparison.models.product_template import (
    BUDGETS,
    USE_CASES,
)

# More columns would not fit on the screen.
MAX_COMPARE_PRODUCTS = 4

# Rows of the comparison table, in display order.
# (technical field name on product.template, label shown on the page)
SPEC_FIELDS = [
    ('brand', 'Brand'),
    ('model_name', 'Model'),
    ('processor', 'Processor (CPU)'),
    ('ram', 'RAM'),
    ('storage_capacity', 'Storage Capacity'),
    ('storage_type', 'Storage Type'),
    ('graphics_card', 'Graphics Card (GPU)'),
    ('screen_size', 'Screen Size'),
    ('screen_resolution', 'Screen Resolution'),
    ('operating_system', 'Operating System'),
]

# Plain-language glossary: (title, one short sentence)
# Shown in the "What do these specs mean?" section under the table.
# It lives in Python (not directly in the XML) because the same sentences
# are used twice: in the glossary and in the (i) tooltips of the table rows
# (SPEC_HELP below). Keeping them in one place means a sentence is changed
# only once and the two can never disagree.
GLOSSARY = [
    ('Processor (CPU)', 'The brain of the computer; it runs programs.'),
    ('RAM', 'Short-term memory; more RAM lets you open more programs at once.'),
    ('Storage', 'Where files and programs are kept; an SSD starts and opens '
                'programs much faster than an HDD.'),
    ('Graphics card (GPU)', 'Draws images; needed for games and video editing.'),
    ('Screen size and resolution', 'Bigger and sharper screens show more on the display.'),
    ('Operating system', 'The software that runs the computer (for example Windows 11).'),
]
# Same data as a dictionary {title: sentence}, to look sentences up by title
GLOSSARY_TEXT = dict(GLOSSARY)

# Tooltip of each table row (same sentences as the glossary)
# {field name: sentence}. Brand and Model have no tooltip (no entry here).
SPEC_HELP = {
    'processor': GLOSSARY_TEXT['Processor (CPU)'],
    'ram': GLOSSARY_TEXT['RAM'],
    'storage_capacity': GLOSSARY_TEXT['Storage'],
    'storage_type': GLOSSARY_TEXT['Storage'],
    'graphics_card': GLOSSARY_TEXT['Graphics card (GPU)'],
    'screen_size': GLOSSARY_TEXT['Screen size and resolution'],
    'screen_resolution': GLOSSARY_TEXT['Screen size and resolution'],
    'operating_system': GLOSSARY_TEXT['Operating system'],
}

# Numeric table rows where the highest value is marked "Best"
BEST_VALUE_ROWS = ['ram', 'storage_capacity', 'screen_size']


def get_spec_value(product, field_name):
    """Return a specification value of a product as readable text.

    Passed to the template, which calls it for every cell of the table.
    The real work is done by the model method _it_spec_text().
    """
    return product._it_spec_text(field_name)


def parse_ids(ids_param):
    """Turn '5,7,abc,5' into [5, 7] (unique, valid integers, max 4).

    Reads the "ids" URL parameter safely: anything that is not a whole
    number is ignored, duplicates are removed, and only the first
    MAX_COMPARE_PRODUCTS ids are kept. The order of the URL is kept, so the
    table columns appear in that order.
    """
    ids = []
    for part in (ids_param or '').split(','):
        part = part.strip()
        if part.isdigit() and int(part) not in ids:
            ids.append(int(part))
    return ids[:MAX_COMPARE_PRODUCTS]


def compare_url(products, use=None, budget=None):
    """Link to the compare page, keeping the products and the chosen answers.

    Used to build every chooser button. A use button keeps the current
    budget, and a budget button keeps the current use, so the visitor can
    change one answer without losing the other.
    Example: compare_url(products, 'study', '2000-2500') ->
        '/it-compare?ids=115%2C46&use=study&budget=2000-2500#it_chooser'
    urlencode() builds the "a=1&b=2" part and escapes special characters
    (the comma becomes %2C, which the browser decodes back).
    "#it_chooser" makes the browser scroll back to the chooser block.
    """
    params = {'ids': ','.join(str(product_id) for product_id in products.ids)}
    if use:
        params['use'] = use
    if budget:
        params['budget'] = budget
    return '/it-compare?%s#it_chooser' % urlencode(params)


def get_best_cells(products):
    """{field name: set of product ids with the best value} for numeric rows.
    Rows with fewer than two numbers, or where all values are equal, are skipped.

    How a "Best" cell is decided, for each row of BEST_VALUE_ROWS:
    1. Turn each product's value into a number (_it_spec_numbers);
       empty or unreadable values are left out.
    2. Skip the row if fewer than 2 products have a number (nothing to
       compare) or if all numbers are equal (no winner).
    3. Otherwise mark every product that has the highest number (two
       products can share "Best").
    Example: RAM 16GB and 8GB -> {'ram': {id of the 16GB product}}.
    """
    best_cells = {}
    numbers = {product.id: product._it_spec_numbers() for product in products}
    for field_name in BEST_VALUE_ROWS:
        # {product id: number}, only for products that have a number
        values = {pid: n[field_name] for pid, n in numbers.items() if n[field_name]}
        if len(values) < 2 or len(set(values.values())) == 1:
            continue
        best = max(values.values())
        best_cells[field_name] = {pid for pid, value in values.items() if value == best}
    return best_cells


class ITProductComparison(http.Controller):
    """Controller of the comparison page."""

    # type='http': returns a web page (not JSON data).
    # auth='public': visitors who are not logged in can open it.
    # website=True: the page is part of the website (website layout, menu,
    # current website and language are available in "request").
    @http.route('/it-compare', type='http', auth='public', website=True)
    def it_compare(self, ids='', use=None, budget=None, **kwargs):
        """Build the comparison page.

        Odoo passes each URL parameter as an argument with the same name:
        ?ids=115,46&use=study gives ids='115,46' and use='study'.
        Parameters not in the URL keep their default value.
        **kwargs collects any other parameter, so unknown ones are ignored
        instead of causing an error.
        """
        # 1. Read the products to compare.
        product_ids = parse_ids(ids)
        # Only show products that visitors are allowed to see: published,
        # not archived, and belonging to this website. An id that fails
        # these checks is simply left out.
        domain = [
            ('id', 'in', product_ids),
            ('is_published', '=', True),
            ('active', '=', True),
        ] + request.website.website_domain()
        products = request.env['product.template'].search(domain)
        # Keep the order given in the URL
        products = products.sorted(key=lambda p: product_ids.index(p.id))

        # 2. Table rows: keep only fields that exist on the product model
        # (a safety check in case a field is removed later).
        ProductTemplate = request.env['product.template']
        specs = [
            (name, label) for name, label in SPEC_FIELDS
            if name in ProductTemplate._fields
        ]

        # 3. Validate the answers.
        # Only accept the answers we know
        # Any other value (typo, edited URL) becomes None, which means
        # "not answered", so the page never breaks on a bad parameter.
        use = use if use in dict(USE_CASES) else None
        budget = budget if budget in [key for key, _label, _limit in BUDGETS] else None

        # 4. Build the chooser buttons: a label, a link, and "active" to
        # highlight the answer that is currently selected.
        use_links = [{
            'label': label,
            'url': compare_url(products, key, budget),
            'active': key == use,
        } for key, label in USE_CASES]
        budget_links = [{
            'label': label,
            'url': compare_url(products, use, key),
            'active': key == budget,
        } for key, label, _limit in BUDGETS]

        # 5. Render the QWeb template "compare_page" of this module.
        # Every key of this dictionary becomes a variable in the template.
        return request.render('it_product_comparison.compare_page', {
            'products': products,
            'specs': specs,
            'get_spec_value': get_spec_value,
            'spec_help': SPEC_HELP,
            'glossary': GLOSSARY,
            'best_cells': get_best_cells(products),
            'use': use,
            'budget': budget,
            'use_links': use_links,
            'budget_links': budget_links,
            # The "Skip" link keeps the use but removes the budget
            'skip_budget_url': compare_url(products, use),
            # Products that get the "Above your budget" badge in the table
            'over_budget_ids': [p.id for p in products if p._it_is_over_budget(budget)],
            # The recommendation is only computed once a use is chosen
            'recommendation': products._it_recommend(use, budget) if use else None,
        })
