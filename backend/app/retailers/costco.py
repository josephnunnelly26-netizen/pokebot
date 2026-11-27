"""Costco: no official stock API, so this uses the polite page check, off by default."""
from .generic import PageCheck


class Store(PageCheck):
    key = "costco"
    name = "Costco"
    homepage = "https://www.costco.com"
    description = ("Manual watch: your list, budget, alerts you trigger and one-tap links. Optional polite page "
                   "check (robots.txt respected, slow, stops if the store refuses), off until you allow it.")
    terms_note = "No public API. Most items need a member login, which this app does not automate."
    default_enabled = True
    optional_page_check = True
    default_request_gap = 15.0
    default_min_interval = 300


MODULE = Store()
