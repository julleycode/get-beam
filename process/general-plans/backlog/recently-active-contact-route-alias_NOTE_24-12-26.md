---
name: report:recently-active-contact-route-alias
description: "The contacts endpoint still uses the URL /contacts/hot after the 'recently active contact' rename"
date: 24-12-26
metadata:
  node_type: memory
  type: report
  feature: general-plans
---

# `/contacts/hot` URL not renamed

`GET /api/v1/sites/{site_id}/contacts/hot` keeps its path: it is a public contract and the router order in `apps/api/main.py` depends on it. To finish the rename, add `/contacts/recently-active` as a second route in `routers/hot_contacts.py`, move the web client to it, then drop the old one.
