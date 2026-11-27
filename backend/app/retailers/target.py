"""Target: no official stock API, so this uses the polite page check, off by default."""
from .generic import PageCheck


class Store(PageCheck):
    key = "target"
    name = "Target"
    homepage = "https://www.target.com"
    description = ("Manual watch: your list, budget, alerts you trigger and one-tap links. Optional polite page "
                   "check (robots.txt respected, slow, stops if the store refuses), off until you allow it.")
    terms_note = "Target has no public product API. Page data on target.com loads in the app, so results may show 'unknown'."
    default_enabled = True
    optional_page_check = True
    default_request_gap = 15.0
    default_min_interval = 300


MODULE = Store()
