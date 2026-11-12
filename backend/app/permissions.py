from enum import StrEnum


class PermissionCode(StrEnum):
    """Everything a role can be allowed to do. Endpoints check these, never role names.

    Reading is allowed to every logged-in user. Each new code also needs a
    migration that inserts it into `permissions` and grants it to admin.
    """

    UNITS_MANAGE = "units.manage"
    ITEMS_MANAGE = "items.manage"  # create, edit, (de)activate
    STOCK_RECEIVE = "stock.receive"  # opening stock and receipts
    STOCK_ADJUST = "stock.adjust"
    CUSTOMERS_MANAGE = "customers.manage"
    DELIVERY_NOTES_EDIT = "delivery_notes.edit"  # create, edit and delete drafts
    DELIVERY_NOTES_CONFIRM = "delivery_notes.confirm"
    DELIVERY_NOTES_CANCEL = "delivery_notes.cancel"
    AUDIT_LOG_VIEW = "audit_log.view"


ADMIN_ROLE = "admin"
