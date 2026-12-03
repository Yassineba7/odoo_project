# When Odoo starts, it imports each installed module like a normal Python
# package, so this file runs first. Importing the sub-packages below is what
# makes Odoo "see" our code: without these lines the new product fields and
# the /it-compare web page would not exist.

# Web pages (URL routes such as /it-compare).
from . import controllers
# Database models (the new fields and helpers on products).
from . import models
