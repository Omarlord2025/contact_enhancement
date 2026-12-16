import frappe
from frappe.desk.search import search_link as _search_link
#customer
def sync_customer_contacts(doc, method=None):
    customers = set()
    before = doc.get_doc_before_save()

    for d in (doc, before):
        if d:
            customers.update(l.link_name for l in d.links if l.link_doctype == "Customer")

    for customer in customers:
        update_customer(customer)

def update_customer(customer):
    parents = frappe.get_all(
        "Dynamic Link",
        filters={"parenttype": "Contact", "link_doctype": "Customer", "link_name": customer},
        pluck="parent",
    )
    names = []
    phones = []

    if parents:
        for c in frappe.get_all("Contact", filters={"name": ["in", parents]}, fields=["first_name", "last_name", "phone", "mobile_no"]):
            names.append(" ".join(filter(None, [c.first_name, c.last_name])))
            phones += [c.phone, c.mobile_no]

        phones += frappe.get_all("Contact Phone", filters={"parent": ["in", parents]}, pluck="phone")

    frappe.db.set_value(
        "Customer",
        customer,
        {
            "custom_contact_names": ", ".join(filter(None, names)),
            "custom_contact_phones": ", ".join(sorted(set(filter(None, phones)))),
        },
        update_modified=False,
    )


#supplier
def sync_supplier_contacts(doc, method=None):
    suppliers = set()
    before = doc.get_doc_before_save()

    for d in (doc, before):
        if d:
            suppliers.update(
                l.link_name for l in d.links if l.link_doctype == "Supplier"
            )

    for supplier in suppliers:
        update_supplier(supplier)


def update_supplier(supplier):
    parents = frappe.get_all(
        "Dynamic Link",
        filters={
            "parenttype": "Contact",
            "link_doctype": "Supplier",
            "link_name": supplier,
        },
        pluck="parent",
    )
    names = []
    phones = []

    if parents:
        for c in frappe.get_all(
            "Contact",
            filters={"name": ["in", parents]},
            fields=["first_name", "last_name", "phone", "mobile_no"],
        ):
            names.append(" ".join(filter(None, [c.first_name, c.last_name])))
            phones += [c.phone, c.mobile_no]

        phones += frappe.get_all(
            "Contact Phone",
            filters={"parent": ["in", parents]},
            pluck="phone",
        )

    frappe.db.set_value(
        "Supplier",
        supplier,
        {
            "custom_contact_names": ", ".join(filter(None, names)),
            "custom_contact_phones": ", ".join(sorted(set(filter(None, phones)))),
        },
        update_modified=False,
    )



@frappe.whitelist()
def search_link(doctype, txt, query=None, filters=None, page_length=10,
                searchfield=None, reference_doctype=None, ignore_user_permissions=False):
    results = _search_link(
        doctype, txt, query=query, filters=filters, page_length=page_length,
        searchfield=searchfield, reference_doctype=reference_doctype,
        ignore_user_permissions=ignore_user_permissions,
    )

    if doctype in ("Customer", "Supplier"):
        for r in results:
            phones = frappe.db.get_value(
                doctype, r.get("value"), "custom_contact_phones"
            )
            desc = r.get("description") or ""
            if phones and phones in desc:
                desc = desc.replace(phones, "")
                r["description"] = ", ".join(
                    p.strip() for p in desc.split(",") if p.strip()
                )

    return results

