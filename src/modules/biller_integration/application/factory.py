"""Pattern #3 (Factory) & Command (Unknown Requery): Config-driven BillerAdapterFactory."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

import httpx

from src.core.config import Settings, get_settings
from src.core.exceptions import (
    BillerInquiryNotSupportedError,
    BillerNotFoundError,
    ValidationDomainError,
)
from src.core.patterns import ICommand
from src.modules.biller_integration.domain.dtos import BillerOutcome, BillerPaymentResponse
from src.modules.biller_integration.infrastructure.adapters import (
    AquaCoSoapAdapter,
    ElectroCoAdapter,
    NetCoBatchCsvAdapter,
    TopUpNetAsyncAdapter,
)
from src.modules.biller_integration.infrastructure.electroco_v2_adapter import ElectroCoV2Adapter
from src.modules.biller_integration.ports.biller_ports import (
    IBillerInquiryPort,
    IBillerPaymentPort,
    IBillerSettlementPort,
    IBillerWebhookPort,
)

AdapterBuilder = Callable[[str, Decimal, Settings, httpx.Client | None], IBillerPaymentPort]


class BillerAdapterFactory:
    """Factory Pattern: resolves concrete biller adapter by (code, api_version) without OCP edits."""

    _custom_registry: dict[tuple[str, str], AdapterBuilder] = {}

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._http_client = http_client

    @classmethod
    def register_adapter(cls, biller_code: str, api_version: str, builder: AdapterBuilder) -> None:
        """Open/Closed extension hook allowing new billers (e.g., GasCo) or API versions without modifying core."""
        cls._custom_registry[(biller_code.upper().strip(), api_version.lower().strip())] = builder

    @classmethod
    def clear_custom_registry(cls) -> None:
        cls._custom_registry.clear()

    def get_payment_adapter(
        self,
        *,
        biller_code: str,
        api_version: str = "v1",
        endpoint_url: str = "",
        timeout_sec: Decimal | None = None,
    ) -> IBillerPaymentPort:
        code = biller_code.upper().strip()
        version = api_version.lower().strip()
        timeout = timeout_sec if timeout_sec is not None else self._settings.live_biller_timeout_sec
        base = endpoint_url or f"{self._settings.mock_billers_url.rstrip('/')}/{code.lower()}"

        if (code, version) in self._custom_registry:
            return self._custom_registry[(code, version)](
                base, timeout, self._settings, self._http_client
            )

        if code == "ELECTROCO" and version == "v1":
            return ElectroCoAdapter(base_url=base, timeout_sec=timeout, client=self._http_client)
        if code == "ELECTROCO" and version == "v2":
            return ElectroCoV2Adapter(
                base_url=base,
                hmac_secret=self._settings.electroco_v2_hmac_secret,
                timeout_sec=timeout,
                client=self._http_client,
            )
        if code == "AQUACO":
            return AquaCoSoapAdapter(
                endpoint_url=base, timeout_sec=timeout, client=self._http_client
            )
        if code == "TOPUPNET":
            return TopUpNetAsyncAdapter(
                base_url=base,
                webhook_secret=self._settings.topupnet_webhook_secret,
                replay_window_sec=self._settings.webhook_replay_window_sec,
                timeout_sec=timeout,
                client=self._http_client,
            )
        if code == "NETCO":
            return NetCoBatchCsvAdapter()

        raise BillerNotFoundError(f"{code} ({version})")

    def get_inquiry_adapter(
        self,
        *,
        biller_code: str,
        api_version: str = "v1",
        endpoint_url: str = "",
        timeout_sec: Decimal | None = None,
    ) -> IBillerInquiryPort:
        adapter = self.get_payment_adapter(
            biller_code=biller_code,
            api_version=api_version,
            endpoint_url=endpoint_url,
            timeout_sec=timeout_sec,
        )
        if not isinstance(adapter, IBillerInquiryPort):
            raise BillerInquiryNotSupportedError(biller_code)
        return adapter

    def get_webhook_adapter(
        self,
        *,
        biller_code: str,
        api_version: str = "v1",
        endpoint_url: str = "",
        timeout_sec: Decimal | None = None,
    ) -> IBillerWebhookPort:
        adapter = self.get_payment_adapter(
            biller_code=biller_code,
            api_version=api_version,
            endpoint_url=endpoint_url,
            timeout_sec=timeout_sec,
        )
        if not isinstance(adapter, IBillerWebhookPort):
            raise ValidationDomainError(
                "BILLER_WEBHOOK_NOT_SUPPORTED",
                f"Biller '{biller_code}' does not implement IBillerWebhookPort.",
            )
        return adapter

    def get_settlement_adapter(
        self,
        *,
        biller_code: str,
        api_version: str = "v1",
        endpoint_url: str = "",
        timeout_sec: Decimal | None = None,
    ) -> IBillerSettlementPort:
        adapter = self.get_payment_adapter(
            biller_code=biller_code,
            api_version=api_version,
            endpoint_url=endpoint_url,
            timeout_sec=timeout_sec,
        )
        if not isinstance(adapter, IBillerSettlementPort):
            raise ValidationDomainError(
                "BILLER_SETTLEMENT_NOT_SUPPORTED",
                f"Biller '{biller_code}' does not implement IBillerSettlementPort.",
            )
        return adapter


class RequeryUnknownPaymentCommand(ICommand[BillerPaymentResponse]):
    """Command Pattern: re-queries biller up to 3 times (+1m, +5m, +15m) for Unknown payments."""

    RETRY_SCHEDULE_MINUTES = (1, 5, 15)

    def __init__(
        self,
        *,
        payment_reference: str,
        adapter: IBillerPaymentPort,
        current_retry_count: int = 0,
    ) -> None:
        self.payment_reference = payment_reference
        self._adapter = adapter
        self.current_retry_count = current_retry_count

    def can_retry(self) -> bool:
        return self.current_retry_count < len(self.RETRY_SCHEDULE_MINUTES)

    def next_delay_minutes(self) -> int | None:
        if not self.can_retry():
            return None
        return self.RETRY_SCHEDULE_MINUTES[self.current_retry_count]

    def execute(self) -> BillerPaymentResponse:
        if not self.can_retry():
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                message="Max 3 retries exhausted; awaiting nightly reconciliation.",
            )
        self.current_retry_count += 1
        return self._adapter.query_status(self.payment_reference)

    def execute_once(self) -> BillerPaymentResponse:
        return self.execute()
