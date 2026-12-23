# Copyright (c) 2026, Omar Sabry and contributors
# For license information, please see license.txt

import inspect

import frappe
from frappe.desk.search import search_link as _search_link

PARTY_DOCTYPES = ("Customer", "Supplier")
_SEARCH_LINK_PARAMS = set(inspect.signature(_search_link).parameters)


def _sync_party_contacts(doc, party_doctype):
	"""Recompute custom_contact_names / custom_contact_phones on every
	party_doctype record linked to doc before or after this save/delete.
	"""
	parties = set()
	before = doc.get_doc_before_save() if hasattr(doc, "get_doc_before_save") else None

	for d in (doc, before):
		if d and d.get("links"):
			parties.update(l.link_name for l in d.links if l.link_doctype == party_doctype and l.link_name)

	for party_name in parties:
		_update_party_contacts(party_doctype, party_name)


def _update_party_contacts(party_doctype, party_name):
	"""Aggregate unique linked Contact names and phone numbers onto a
	Customer or Supplier without bumping its modified timestamp.
	"""
	if not party_name or not frappe.db.exists(party_doctype, party_name):
		return

	parents = frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": "Contact", "link_doctype": party_doctype, "link_name": party_name},
		pluck="parent",
	)

	names = []
	phones = []

	if parents:
		unique_parents = list(dict.fromkeys(parents))
		for c in frappe.get_all(
			"Contact",
			filters={"name": ["in", unique_parents]},
			fields=["first_name", "last_name", "phone", "mobile_no"],
			order_by="creation asc, name asc",
		):
			full_name = " ".join(filter(None, [(c.first_name or "").strip(), (c.last_name or "").strip()]))
			if full_name:
				names.append(full_name)
			phones.extend([c.phone, c.mobile_no])

		phones.extend(
			frappe.get_all(
				"Contact Phone",
				filters={"parent": ["in", unique_parents]},
				pluck="phone",
			)
		)

	unique_names = list(dict.fromkeys(names))
	unique_phones = sorted({p.strip() for p in phones if p and p.strip()})

	frappe.db.set_value(
		party_doctype,
		party_name,
		{
			"custom_contact_names": ", ".join(unique_names),
			"custom_contact_phones": ", ".join(unique_phones),
		},
		update_modified=False,
	)


def sync_customer_contacts(doc, method=None):
	_sync_party_contacts(doc, "Customer")


def update_customer(customer):
	_update_party_contacts("Customer", customer)


def sync_supplier_contacts(doc, method=None):
	_sync_party_contacts(doc, "Supplier")


def update_supplier(supplier):
	_update_party_contacts("Supplier", supplier)


def backfill_all_party_contacts():
	"""One-time backfill helper for existing Customer and Supplier records."""
	counts = {}
	for party_doctype in PARTY_DOCTYPES:
		names = frappe.get_all(party_doctype, pluck="name")
		for name in names:
			_update_party_contacts(party_doctype, name)
		counts[party_doctype] = len(names)
	return counts


def _strip_phones_from_description(description, raw_phones):
	"""Remove a party's custom_contact_phones tokens from a search_link
	description string without disturbing unrelated description parts.
	"""
	if not description or not raw_phones:
		return description

	phone_tokens = {p.strip() for p in raw_phones.split(",") if p.strip()}
	if not phone_tokens:
		return description

	parts = [part.strip() for part in description.split(",")]
	cleaned = [part for part in parts if part and part not in phone_tokens]
	return ", ".join(cleaned)


@frappe.whitelist()
def search_link(*args, **kwargs):
	forward_kwargs = {k: v for k, v in kwargs.items() if k in _SEARCH_LINK_PARAMS}
	results = _search_link(*args, **forward_kwargs)
	doctype = kwargs.get("doctype") or (args[0] if args else None)

	if doctype in PARTY_DOCTYPES and results:
		values = [r.get("value") for r in results if r.get("value")]
		if values:
			phone_rows = frappe.get_all(
				doctype,
				filters={"name": ["in", values]},
				fields=["name", "custom_contact_phones"],
			)
			phones_by_name = {row.name: row.custom_contact_phones for row in phone_rows if row.custom_contact_phones}
			for r in results:
				phones = phones_by_name.get(r.get("value"))
				if phones and r.get("description"):
					r["description"] = _strip_phones_from_description(r["description"], phones)

	return results
