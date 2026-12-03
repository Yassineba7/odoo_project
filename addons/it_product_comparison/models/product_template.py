"""Product model extension for the IT Product Comparison module.

What this file adds to products:
1. The technical specification fields (brand, processor, RAM, storage, ...).
   They are stored in the database and shown in the "Technical
   Specifications" tab of the product form (views/product_template_views.xml).
2. The comparison helpers used by the /it-compare page:
   - turn spec text into numbers ("16GB" -> 16),
   - score the compared products for a use case (study, gaming, ...),
   - pick the recommended product and write plain-language reasons.

Odoo vocabulary used in this file:
- model: a Python class linked to a database table (here, products).
- record: one row of that table (one product).
- recordset: a group of records. In Odoo, "self" in a model method is a
  recordset; it can contain zero, one or many products. Looping over it
  ("for product in self") gives one product at a time.
"""
import re

from odoo import fields, models

# ---------------------------------------------------------------------------
# Guided chooser settings. Change the numbers here to tune the advice.
# ---------------------------------------------------------------------------

# How much each spec counts for each use case.
# 'price' means "a lower price is better".
#
# A weight is the maximum number of points a spec can give. The product with
# the best value for a spec gets all the points; the others get a share in
# proportion to their value (see _it_recommend). A bigger weight means the
# spec matters more for that use. Specs not listed for a use are ignored.
#
# - study:  enough RAM to keep many tabs/programs open matters most;
#           storage and processor next; a low price is a small bonus.
# - work:   the processor matters most (office programs, many tasks),
#           then RAM and storage.
# - gaming: the graphics card matters most by far, then processor and RAM.
# - design: photo/video editing needs lots of RAM and a good graphics card;
#           a sharper screen (higher resolution) is a small bonus.
USE_CASE_WEIGHTS = {
    'study': {'ram': 3, 'storage': 2, 'cpu': 2, 'price': 1},
    'work': {'cpu': 3, 'ram': 2, 'storage': 2},
    'gaming': {'gpu': 4, 'cpu': 2, 'ram': 2},
    'design': {'ram': 3, 'gpu': 3, 'cpu': 2, 'resolution': 1},
}

# The four buttons of question 1: (key used in the URL, button label).
# Example: the "Gaming" button links to ...&use=gaming
USE_CASES = [
    ('study', 'Study'),
    ('work', 'Work and office'),
    ('gaming', 'Gaming'),
    ('design', 'Design and editing'),
]

# The three buttons of question 2:
# (key used in the URL, button label, highest price in DT or None).
# None means there is no upper limit, so no product is "above" that budget.
BUDGETS = [
    ('under-2000', 'Under 2,000 DT', 2000),
    ('2000-2500', '2,000 to 2,500 DT', 2500),
    ('above-2500', 'Above 2,500 DT', None),
]

# Points removed from a product whose price is above the chosen budget.
# For comparison, a use case gives at most 7 to 9 points in total (the sum of
# its weights), so a penalty of 3 is large: an over-budget product usually
# loses, unless it is much better than the others.
BUDGET_PENALTY = 3

# Storage type: an SSD is faster than an HDD, NVMe is a faster kind of SSD.
STORAGE_TYPE_LEVEL = {'hdd': 1, 'ssd': 2, 'nvme': 3}

# Words found in the graphics card name.
# A dedicated card is a separate, more powerful chip for graphics; integrated
# graphics are built into the processor and are weaker.
DEDICATED_GPU_WORDS = ['gtx', 'rtx', 'radeon rx']
INTEGRATED_GPU_WORDS = ['intel iris', 'iris xe', 'intel uhd', 'intel hd',
                        'radeon graphics', 'integrated']

# A "weight" key can cover more than one number (storage = size + type).
# The storage score is the average of the size score and the type score.
WEIGHT_PARTS = {
    'storage': ['storage_capacity', 'storage_type'],
}

# Texts used to write the reasons in the recommendation box.
# number key -> (field shown to the user, short label, "better" wording,
#                why it matters in plain language)
# Example result: "More RAM: 16GB vs 8GB on Acer Aspire 5, so you can keep
# more programs open at once."
REASON_INFO = {
    'ram': ('ram', 'RAM', 'More RAM',
            'you can keep more programs open at once'),
    'storage_capacity': ('storage_capacity', 'Storage', 'More storage',
                         'there is more room for files and programs'),
    'storage_type': ('storage_type', 'Storage type', 'Faster storage type',
                     'the computer starts and opens programs faster'),
    'cpu': ('processor', 'Processor', 'Stronger processor',
            'programs run faster'),
    'gpu': ('graphics_card', 'Graphics card', 'Better graphics card',
            'games and video editing run more smoothly'),
    'resolution': ('screen_resolution', 'Screen resolution', 'Sharper screen',
                   'images and text look more detailed'),
    'price': ('list_price', 'Price', 'Lower price', 'you spend less'),
}

# At most 3 positive reasons are shown (missing-data notes come on top).
MAX_REASONS = 3


# ---------------------------------------------------------------------------
# Turn spec text into numbers. Each function returns None when the value is
# missing or not understood: we never invent a value.
# The specs are typed by hand in the product form ("16GB", "16 GB", "1TB"),
# so we read them with regular expressions (re): small text patterns that
# find a number and its unit inside a string.
# ---------------------------------------------------------------------------

def parse_size_gb(text):
    """Read a memory or storage size and return it in GB.

    Takes: the text of the field (can be empty/False).
    Returns: a number in GB, or None if no number is found.
    Examples: '16GB' -> 16, '512 GB' -> 512, '1TB' -> 1000, False -> None.
    A number without a unit is taken as GB.
    """
    # Pattern: a number (maybe with decimals), optional spaces, optional unit.
    match = re.search(r'(\d+(?:\.\d+)?)\s*(tb|gb)?', (text or '').lower())
    if not match:
        return None
    number = float(match.group(1))
    if match.group(2) == 'tb':
        number *= 1000
    # "0GB" is treated as missing, like an empty field
    return number or None


def cpu_level(text):
    """Processor level, decided from the text of its name:
    i9 / Ryzen 9 -> 4, i7 / Ryzen 7 -> 3, i5 / Ryzen 5 -> 2, i3 / Ryzen 3 -> 1.
    Other names (Apple M3, Snapdragon, ...) give None: we do not guess.

    Takes: the processor text, e.g. 'Intel Core i5-1335U'.
    Returns: a level from 1 to 4, or None.
    Examples: 'Intel Core i7-1355U' -> 3, 'AMD Ryzen 5 7530U' -> 2,
              'Apple M3' -> None.
    This is a simple rule of thumb based on the product family name; it does
    not look at the processor generation or speed.
    """
    text = (text or '').lower()
    # \b means "word boundary", so "i5" matches in "core i5-1335u" but not
    # inside a longer word. First try Intel (i3..i9), then AMD (Ryzen 3..9).
    match = (re.search(r'\bi([3579])\b', text)
             or re.search(r'\bryzen\s*([3579])\b', text))
    if not match:
        return None
    # The digit found (3, 5, 7 or 9) becomes the level 1, 2, 3 or 4
    return {'3': 1, '5': 2, '7': 3, '9': 4}[match.group(1)]


def gpu_level(text):
    """Dedicated graphics card (GTX, RTX, Radeon RX) -> 2,
    integrated graphics (Intel Iris, Intel UHD, Radeon Graphics) -> 1,
    unknown name -> None.

    Takes: the graphics card text.
    Returns: 2, 1 or None.
    Examples: 'GTX 1650' -> 2, 'Intel Iris Xe' -> 1, 'Adreno 710' -> None.
    Dedicated words are checked first, so 'AMD Radeon RX 6500M' gives 2
    even though it also contains "radeon".
    """
    text = (text or '').lower()
    if any(word in text for word in DEDICATED_GPU_WORDS):
        return 2
    if any(word in text for word in INTEGRATED_GPU_WORDS):
        return 1
    return None


def resolution_pixels(text):
    """Read a screen resolution and return its number of pixels.

    Takes: the resolution text, written "width x height".
    Returns: width * height, or None if the text has no such pattern.
    Example: '1920x1080' -> 2073600, '2560 x 1664' -> 4259840.
    More pixels means a sharper screen.
    """
    # Two numbers of 3 to 5 digits separated by "x", "×" or "*"
    match = re.search(r'(\d{3,5})\s*[x×*]\s*(\d{3,5})', (text or '').lower())
    if not match:
        return None
    return int(match.group(1)) * int(match.group(2))


def format_price(price):
    """Format a price for the reasons text. Example: 1899.0 -> '1,899 DT'."""
    return '{:,.0f} DT'.format(price)


class ProductTemplate(models.Model):
    """Extension of Odoo's existing product model.

    _inherit = 'product.template' does not create a new model: it adds our
    fields and methods to the existing product model (and its database
    table). "product.template" is the product as shown in the shop.
    """
    _inherit = 'product.template'

    # Technical specification fields. Each line adds a column to the product
    # table. Char = free text, Selection = a fixed list of choices
    # (stored key, label shown), Float = decimal number.
    # Sizes are free text ("16GB") so the shop staff can type them freely;
    # the helpers above turn them into numbers when needed.
    brand = fields.Char(string='Brand')
    model_name = fields.Char(string='Model')
    processor = fields.Char(string='Processor (CPU)')
    ram = fields.Char(string='RAM')
    storage_capacity = fields.Char(string='Storage Capacity')
    storage_type = fields.Selection(
        selection=[
            ('hdd', 'HDD'),
            ('ssd', 'SSD'),
            ('nvme', 'NVMe'),
        ],
        string='Storage Type',
    )
    graphics_card = fields.Char(string='Graphics Card (GPU)')
    screen_size = fields.Float(string='Screen Size')
    screen_resolution = fields.Char(string='Screen Resolution')
    operating_system = fields.Selection(
        selection=[
            ('windows_11', 'Windows 11'),
            ('windows_10', 'Windows 10'),
            ('macos', 'macOS'),
            ('linux', 'Linux'),
            ('chromeos', 'ChromeOS'),
            ('android', 'Android'),
            ('ios', 'iOS'),
            ('other', 'Other'),
        ],
        string='Operating System',
    )

    # Method names start with "_" by Odoo convention: they are helpers for
    # our own code and templates, and cannot be called from outside
    # (for example by an external API call).

    def _get_it_compare_candidates(self, limit=3):
        """Other published products of the same eCommerce category.

        Used on the shop product page to fill the "Compare with" list.
        Returns: a recordset of at most `limit` other products that share a
        shop category with this product, are published, and belong to the
        current website. Empty if the product has no shop category.
        """
        # ensure_one(): stop with an error if "self" is not exactly one product
        self.ensure_one()
        if not self.public_categ_ids:
            # self.browse() with no ids = an empty recordset of products
            return self.browse()
        website = self.env['website'].get_current_website()
        # A "domain" is Odoo's search filter: a list of
        # (field, operator, value) conditions, all combined with AND.
        domain = [
            ('id', '!=', self.id),
            ('public_categ_ids', 'in', self.public_categ_ids.ids),
            ('is_published', '=', True),
        ] + website.website_domain()  # only products of this website
        return self.search(domain, limit=limit)

    def _it_spec_text(self, field_name):
        """Return a specification value as readable text ('' if empty).

        Used to fill the comparison table and to write the reasons.
        - empty value -> '' (the table then shows '-')
        - price -> '1,899 DT'
        - selection field -> its label ('ssd' -> 'SSD')
        - linked record (many2one) -> its name
        - anything else -> converted to text (15.6 -> '15.6')
        """
        self.ensure_one()
        # _fields lists every field of the model; .get() avoids an error if
        # the field name does not exist.
        field = self._fields.get(field_name)
        if not field:
            return ''
        value = self[field_name]
        if not value:
            return ''
        if field_name == 'list_price':
            return format_price(value)
        if field.type == 'selection':
            # Build {stored key: label}, in the user's language
            labels = dict(field._description_selection(self.env))
            return labels.get(value, value)
        if field.type == 'many2one':
            return value.display_name
        return str(value)

    def _it_spec_numbers(self):
        """Specs turned into numbers, used for scoring. None = missing data.

        Returns a dictionary for one product, for example:
        {'ram': 16.0, 'storage_capacity': 512.0, 'storage_type': 2,
         'cpu': 2, 'gpu': 1, 'resolution': 2073600, 'screen_size': 15.6,
         'price': 2199.0}
        A screen size or price of 0 is treated as missing (None).
        """
        self.ensure_one()
        return {
            'ram': parse_size_gb(self.ram),
            'storage_capacity': parse_size_gb(self.storage_capacity),
            'storage_type': STORAGE_TYPE_LEVEL.get(self.storage_type),
            'cpu': cpu_level(self.processor),
            'gpu': gpu_level(self.graphics_card),
            'resolution': resolution_pixels(self.screen_resolution),
            'screen_size': self.screen_size or None,
            'price': self.list_price or None,
        }

    def _it_is_over_budget(self, budget):
        """True if the price is above the highest price of the budget.

        Takes: a budget key from BUDGETS ('under-2000', ...) or None.
        Returns False when no budget is chosen, or for 'above-2500'
        (no upper limit).
        Example: a 2,199 DT product with 'under-2000' -> True.
        """
        self.ensure_one()
        # {'under-2000': 2000, '2000-2500': 2500, 'above-2500': None}
        max_price = dict((key, limit) for key, _label, limit in BUDGETS).get(budget)
        return bool(max_price) and self.list_price > max_price

    def _it_recommend(self, use, budget=None):
        """Pick the product of this recordset that best fits a use case.

        Each spec gets a score from 0 to 1 compared with the best product
        (value / best value), multiplied by its weight in USE_CASE_WEIGHTS.
        Missing values are skipped. Products above the budget lose
        BUDGET_PENALTY points. Returns None if the use case is unknown.

        "self" is the recordset of compared products (2 to 4 products).

        Step by step:
        1. Turn the specs of every product into numbers (_it_spec_numbers).
        2. For each spec, find the best value among the compared products
           (the highest, or the lowest for the price).
        3. Score of one spec = value / best value, so the best product gets
           1 and the others get less. For the price: best (lowest) / value.
           Example with RAM: 16GB vs 8GB -> 1.0 and 0.5.
        4. Multiply by the weight of the spec for the chosen use case and add
           everything up. Example, study, RAM weight 3: 3.0 and 1.5 points.
        5. If the product is above the chosen budget, remove BUDGET_PENALTY.
        6. The product with the highest total wins.

        Missing data: if a product has no value for a spec (or a value we
        cannot read, like "Apple M3"), that spec gives it 0 points. We do not
        guess a value. The reasons then say "missing data".

        Returns a dictionary used by the template:
        {'use', 'use_label', 'product' (the winner), 'over_budget',
         'reasons' (list of sentences), 'results' (score of every product),
         'max_score' (sum of the weights, the best possible score)}.
        """
        weights = USE_CASE_WEIGHTS.get(use)
        if not weights or len(self) < 2:
            return None
        # Step 1: {product id: {spec: number or None}}
        numbers = {product.id: product._it_spec_numbers() for product in self}

        def spec_score(product, key):
            """Steps 2 and 3: score from 0 to 1 of one spec of one product,
            or None if the product has no value for it."""
            value = numbers[product.id][key]
            # Values of all products that have this spec (missing ones skipped)
            known = [n[key] for n in numbers.values() if n[key]]
            if not value:
                return None
            if key == 'price':  # lower is better
                return min(known) / value
            return value / max(known)

        results = []
        for product in self:
            # Step 4: add up the weighted scores of this product
            score = 0.0
            for weight_key, weight in weights.items():
                # Most weight keys are one spec; 'storage' is two
                # (size and type), see WEIGHT_PARTS.
                parts = [spec_score(product, key)
                         for key in WEIGHT_PARTS.get(weight_key, [weight_key])]
                # Drop missing values. If nothing is left, the spec adds 0.
                parts = [part for part in parts if part is not None]
                if parts:
                    score += weight * sum(parts) / len(parts)
            # Step 5: budget penalty
            over_budget = product._it_is_over_budget(budget)
            if over_budget:
                score -= BUDGET_PENALTY
            results.append({
                'product': product,
                'score': round(score, 1),
                'over_budget': over_budget,
            })

        # Step 6: the winner is the highest score.
        # max() keeps the first product (URL order) when scores are equal
        best = max(results, key=lambda result: result['score'])
        winner = best['product']
        return {
            'use': use,
            'use_label': dict(USE_CASES)[use],
            'product': winner,
            'over_budget': best['over_budget'],
            'reasons': self._it_reasons(winner, weights, numbers, budget),
            'results': results,
            'max_score': sum(weights.values()),
        }

    def _it_reasons(self, winner, weights, numbers, budget):
        """Plain-language reasons, built from the real spec values.

        Takes: the winning product, the weights of the chosen use case, the
        numbers computed in _it_recommend, and the budget key (or None).
        Returns: a list of sentences, in this order:
        1. "Fits your budget ..." if the winner is in the budget and some
           other product is not.
        2. Specs where the winner is strictly better than all the others,
           most important spec (highest weight) first.
        3. Specs where the winner is equal to the best of the others.
        Only the first MAX_REASONS (3) of these are kept. Then:
        4. One "missing data" note for every spec that some product is
           missing, so the user knows it was not counted.
        Specs where the winner is worse are not listed: the page asks the
        user to check the full table below.
        """
        # self - winner = the compared products without the winner
        others = self - winner
        reasons_better, reasons_same, notes_missing = [], [], []

        # Budget: the winner fits, some others do not
        # filtered() keeps only the records for which the function is True
        over = others.filtered(lambda p: p._it_is_over_budget(budget))
        if budget and over and not winner._it_is_over_budget(budget):
            reasons_better.append('Fits your budget ({}), while {} {} above it.'.format(
                format_price(winner.list_price),
                ', '.join(over.mapped('name')),  # mapped('name') = list of names
                'is' if len(over) == 1 else 'are'))

        # Most important specs first
        for weight_key in sorted(weights, key=weights.get, reverse=True):
            for key in WEIGHT_PARTS.get(weight_key, [weight_key]):
                field_name, label, better_label, why = REASON_INFO[key]

                # Missing data note (for any compared product, winner included)
                missing = self.filtered(lambda p: not numbers[p.id][key])
                if missing:
                    # A value that is filled in but not understood (e.g. "Apple M3")
                    # is shown in quotes, so the user knows why it was skipped.
                    names = ', '.join(
                        '{} ("{}" could not be rated)'.format(p.name, p._it_spec_text(field_name))
                        if p._it_spec_text(field_name) else p.name
                        for p in missing)
                    notes_missing.append('{}: missing data for {}, so it was not counted.'.format(
                        label, names))

                # Compare the winner with the other products that have a value
                value = numbers[winner.id][key]
                known_others = others.filtered(lambda p: numbers[p.id][key])
                if not value or not known_others:
                    continue
                other_values = [numbers[p.id][key] for p in known_others]
                if key == 'price':
                    # For the price, lower is better
                    is_better = value < min(other_values)
                    is_same = value == min(other_values)
                else:
                    is_better = value > max(other_values)
                    is_same = value == max(other_values)
                if is_better:
                    # Show the real values, e.g. "16GB vs 8GB on Acer Aspire 5"
                    compared = ', '.join('{} on {}'.format(p._it_spec_text(field_name), p.name)
                                         for p in known_others)
                    reasons_better.append('{}: {} vs {}, so {}.'.format(
                        better_label, winner._it_spec_text(field_name), compared, why))
                elif is_same:
                    reasons_same.append('{}: {}, as good as the best of the others.'.format(
                        label, winner._it_spec_text(field_name)))

        # "Better" reasons first, then "same"; keep at most 3, then add notes
        reasons = (reasons_better + reasons_same)[:MAX_REASONS]
        return reasons + notes_missing
