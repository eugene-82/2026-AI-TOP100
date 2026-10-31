from . import models


class TypedMethods:
    async def api_01(
        self, request: models.API01Input, *, permit=None
    ) -> models.Products:
        return await self.call("API-01", request, permit=permit)

    async def api_02(
        self, request: models.API02Input, *, permit=None
    ) -> list[models.Products]:
        return await self.call("API-02", request, permit=permit)

    async def api_03(self, request: models.API03Input, *, permit=None) -> models.Lots:
        return await self.call("API-03", request, permit=permit)

    async def api_04(
        self, request: models.API04Input, *, permit=None
    ) -> models.LotInvestigations:
        return await self.call("API-04", request, permit=permit)

    async def api_05(
        self, request: models.API05Input, *, permit=None
    ) -> list[models.Tickets]:
        return await self.call("API-05", request, permit=permit)

    async def api_06(
        self, request: models.API06Input, *, permit=None
    ) -> list[models.Tickets]:
        return await self.call("API-06", request, permit=permit)

    async def api_07(self, request: models.API07Input, *, permit=None) -> models.Orders:
        return await self.call("API-07", request, permit=permit)

    async def api_08(
        self, request: models.API08Input, *, permit=None
    ) -> list[models.Orders]:
        return await self.call("API-08", request, permit=permit)

    async def api_09(
        self, request: models.API09Input, *, permit=None
    ) -> list[models.Orders]:
        return await self.call("API-09", request, permit=permit)

    async def api_10(
        self, request: models.API10Input, *, permit=None
    ) -> models.Shipments:
        return await self.call("API-10", request, permit=permit)

    async def api_11(
        self, request: models.API11Input, *, permit=None
    ) -> list[models.Shipments]:
        return await self.call("API-11", request, permit=permit)

    async def api_12(
        self, request: models.API12Input, *, permit=None
    ) -> models.Members:
        return await self.call("API-12", request, permit=permit)

    async def api_13(
        self, request: models.API13Input, *, permit=None
    ) -> list[models.Members]:
        return await self.call("API-13", request, permit=permit)

    async def api_14(
        self, request: models.API14Input, *, permit=None
    ) -> list[models.Members]:
        return await self.call("API-14", request, permit=permit)

    async def api_15(
        self, request: models.API15Input, *, permit=None
    ) -> list[models.PointEntries]:
        return await self.call("API-15", request, permit=permit)

    async def api_16(
        self, request: models.API16Input, *, permit=None
    ) -> list[models.Coupons]:
        return await self.call("API-16", request, permit=permit)

    async def api_17(
        self, request: models.API17Input, *, permit=None
    ) -> models.Payments:
        return await self.call("API-17", request, permit=permit)

    async def api_18(
        self, request: models.API18Input, *, permit=None
    ) -> list[models.Payments]:
        return await self.call("API-18", request, permit=permit)

    async def api_19(
        self, request: models.API19Input, *, permit=None
    ) -> models.Subscriptions:
        return await self.call("API-19", request, permit=permit)

    async def api_20(
        self, request: models.API20Input, *, permit=None
    ) -> models.Promotions:
        return await self.call("API-20", request, permit=permit)

    async def api_21(
        self, request: models.API21Input, *, permit=None
    ) -> list[models.Inventory]:
        return await self.call("API-21", request, permit=permit)

    async def api_22(
        self, request: models.API22Input, *, permit=None
    ) -> models.OrderRestoreRequestsReceipt:
        return await self.call("API-22", request, permit=permit)

    async def api_23(
        self, request: models.API23Input, *, permit=None
    ) -> models.OrderChangeRequestsReceipt:
        return await self.call("API-23", request, permit=permit)

    async def api_24(
        self, request: models.API24Input, *, permit=None
    ) -> models.AddressChangeRequestsReceipt:
        return await self.call("API-24", request, permit=permit)

    async def api_25(
        self, request: models.API25Input, *, permit=None
    ) -> models.ScheduleChangeRequestsReceipt:
        return await self.call("API-25", request, permit=permit)

    async def api_26(
        self, request: models.API26Input, *, permit=None
    ) -> models.OrderMemosReceipt:
        return await self.call("API-26", request, permit=permit)

    async def api_27(
        self, request: models.API27Input, *, permit=None
    ) -> models.ExpediteRequestsReceipt:
        return await self.call("API-27", request, permit=permit)

    async def api_28(
        self, request: models.API28Input, *, permit=None
    ) -> models.ReshipRequestsReceipt:
        return await self.call("API-28", request, permit=permit)

    async def api_29(
        self, request: models.API29Input, *, permit=None
    ) -> models.RefundsReceipt:
        return await self.call("API-29", request, permit=permit)

    async def api_30(
        self, request: models.API30Input, *, permit=None
    ) -> list[models.Refunds]:
        return await self.call("API-30", request, permit=permit)

    async def api_31(
        self, request: models.API31Input, *, permit=None
    ) -> models.PaymentCancellationRequestsReceipt:
        return await self.call("API-31", request, permit=permit)

    async def api_32(
        self, request: models.API32Input, *, permit=None
    ) -> models.CashReceiptRequestsReceipt:
        return await self.call("API-32", request, permit=permit)

    async def api_33(
        self, request: models.API33Input, *, permit=None
    ) -> models.CouponIssueRequestsReceipt:
        return await self.call("API-33", request, permit=permit)

    async def api_34(
        self, request: models.API34Input, *, permit=None
    ) -> models.RewardRequestsReceipt:
        return await self.call("API-34", request, permit=permit)

    async def api_35(
        self, request: models.API35Input, *, permit=None
    ) -> models.EscalationsReceipt:
        return await self.call("API-35", request, permit=permit)

    async def api_36(
        self, request: models.API36Input, *, permit=None
    ) -> models.Escalations:
        return await self.call("API-36", request, permit=permit)

    async def api_37(
        self, request: models.API37Input, *, permit=None
    ) -> models.ReshipChargeRequestsReceipt:
        return await self.call("API-37", request, permit=permit)

    async def api_38(
        self, request: models.API38Input, *, permit=None
    ) -> models.PickupRequestsReceipt:
        return await self.call("API-38", request, permit=permit)

    async def api_39(
        self, request: models.API39Input, *, permit=None
    ) -> models.RestockNotificationRequestsReceipt:
        return await self.call("API-39", request, permit=permit)

    async def api_40(
        self, request: models.API40Input, *, permit=None
    ) -> models.SubscriptionChangeRequestsReceipt:
        return await self.call("API-40", request, permit=permit)

    async def resetmyactiondata(
        self, request: models.ResetDataInput, *, permit=None
    ) -> None:
        return await self.call("resetMyActionData", request, permit=permit)
