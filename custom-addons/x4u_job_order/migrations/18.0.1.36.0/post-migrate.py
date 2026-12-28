def migrate(cr, version):
    """Spec v0.20: the orders that already have a CKD line show their CKD columns."""
    cr.execute(
        "UPDATE purchase_order SET x4u_ckd = TRUE WHERE id IN (SELECT order_id FROM purchase_order_line WHERE x4u_ckd)"
    )
