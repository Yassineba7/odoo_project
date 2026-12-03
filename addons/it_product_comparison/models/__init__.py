# Loads product_template.py. Importing it registers our extension of the
# product model, so Odoo adds the new fields to the database on upgrade.
from . import product_template
