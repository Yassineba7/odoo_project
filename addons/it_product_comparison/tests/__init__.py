# Odoo looks for tests in the "tests" package of a module. Only the test
# files imported here are run (with --test-enable), so each new test file
# must be added to this list.
from . import test_product_template
