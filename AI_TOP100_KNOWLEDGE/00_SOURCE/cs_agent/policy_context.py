from pydantic import BaseModel, ConfigDict


class PolicyContext(BaseModel):
    """Reference separation; unresolved sources never authorize action."""

    model_config = ConfigDict(extra="forbid")
    general_rule: str | None = None
    product_special_rule: str | None = None
    purchase_time: str | None = None
    customer_facts: dict = {}
    product_page_source: str | None = None

    def sweetness_resolution(self):
        if not all(
            (
                self.general_rule,
                self.product_special_rule,
                self.purchase_time,
                self.product_page_source,
                self.customer_facts,
            )
        ):
            return "UNVERIFIED"
        return "CONFLICT_REQUIRES_REVIEW_AND_CUSTOMER_CHOICE"
