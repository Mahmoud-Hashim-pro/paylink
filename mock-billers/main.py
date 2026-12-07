"""PayLink Mock Billers Service (ElectroCo v1 REST, AquaCo SOAP/XML, TopUpNet Async, SMS/Push + Fault Injection)."""

from __future__ import annotations

import asyncio
import uuid
from decimal import Decimal
from typing import Any

import defusedxml.ElementTree as DefusedET
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

app = FastAPI(title="PayLink Mock Billers Server", version="1.0.0")

# In-memory deterministic bill registry & fault injection controls
DEFAULT_BILLS: dict[str, Decimal] = {
    "123456789": Decimal("350.00"),
    "987654321": Decimal("120.00"),
    "111222333": Decimal("500.00"),
    "WATER-001": Decimal("120.00"),
    "WATER-002": Decimal("350.00"),
}

FAULTS: dict[str, Any] = {
    "electroco_delay_sec": 0.0,
    "electroco_refuse": False,
    "electroco_down": False,
    "aquaco_delay_sec": 0.0,
    "aquaco_down": False,
    "topupnet_down": False,
    "sms_down": False,
    "push_down": False,
}

RECORDED_PAYMENTS: dict[str, dict[str, str]] = {}


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "healthy", "service": "mock-billers", "faults": FAULTS}


@app.post("/mock/faults")
async def set_faults(payload: dict[str, Any]) -> dict[str, Any]:
    for key, val in payload.items():
        if key in FAULTS:
            FAULTS[key] = val
    return {"status": "updated", "faults": FAULTS}


@app.post("/mock/reset")
async def reset_mock() -> dict[str, Any]:
    for key in FAULTS:
        FAULTS[key] = 0.0 if key.endswith("_sec") else False
    RECORDED_PAYMENTS.clear()
    return {"status": "reset", "faults": FAULTS}


# ---------------------------------------------------------------------------
# 1. ElectroCo v1 (REST / JSON, amounts in EGP pounds)
# ---------------------------------------------------------------------------


@app.get("/electroco/v1/bills/{meter_number}")
async def electroco_v1_inquire(meter_number: str) -> Response:
    if FAULTS["electroco_down"]:
        return JSONResponse(status_code=503, content={"error_code": "ELECTROCO_UNAVAILABLE"})
    if FAULTS["electroco_delay_sec"] > 0:
        await asyncio.sleep(FAULTS["electroco_delay_sec"])
    due = DEFAULT_BILLS.get(meter_number, Decimal("350.00"))
    return JSONResponse(
        content={
            "meter_number": meter_number,
            "amount_due": f"{due:.2f}",
            "currency": "EGP",
            "customer_name": "Sara Ahmed",
            "inquiry_ref": f"ELEC-INQ-{meter_number}",
        }
    )


@app.post("/electroco/v1/payments")
async def electroco_v1_pay(payload: dict[str, Any]) -> Response:
    if FAULTS["electroco_down"]:
        return JSONResponse(status_code=503, content={"error_code": "ELECTROCO_UNAVAILABLE"})
    meter = str(payload.get("meter_number", ""))
    delay = float(FAULTS["electroco_delay_sec"])
    # Special deterministic meter trigger for Postman/E2E Hard Case #2 timeout test!
    if meter == "999999999" and delay == 0.0:
        delay = 12.0
    if delay > 0:
        await asyncio.sleep(delay)

    pay_ref = str(payload.get("payment_reference", ""))
    if FAULTS["electroco_refuse"] or meter == "000000000":
        RECORDED_PAYMENTS[pay_ref] = {
            "status": "REFUSED",
            "error_code": "ERR_INVALID_METER",
            "message": "Meter account closed",
        }
        return JSONResponse(status_code=422, content=RECORDED_PAYMENTS[pay_ref])

    biller_ref = f"ELEC-{uuid.uuid4().hex[:8].upper()}"
    RECORDED_PAYMENTS[pay_ref] = {"status": "PAID", "biller_reference": biller_ref}
    return JSONResponse(content=RECORDED_PAYMENTS[pay_ref])


@app.get("/electroco/v1/payments/{payment_reference}")
async def electroco_v1_query(payment_reference: str) -> Response:
    if FAULTS["electroco_down"]:
        return JSONResponse(status_code=503, content={"error_code": "ELECTROCO_UNAVAILABLE"})
    record = RECORDED_PAYMENTS.get(payment_reference)
    if not record:
        return JSONResponse(status_code=404, content={"status": "PENDING"})
    return JSONResponse(content=record)


# ---------------------------------------------------------------------------
# 2. AquaCo (SOAP / XML over HTTP — rejects overpayment > bill due)
# ---------------------------------------------------------------------------


@app.post("/aquaco/soap")
async def aquaco_soap(request: Request) -> Response:
    if FAULTS["aquaco_down"]:
        return Response(content="Service Unavailable", status_code=503)
    if FAULTS["aquaco_delay_sec"] > 0:
        await asyncio.sleep(float(FAULTS["aquaco_delay_sec"]))

    raw = await request.body()
    root = DefusedET.fromstring(raw.decode("utf-8"))
    action = request.headers.get("SOAPAction", "")

    if "InquireWaterBill" in action or root.find(".//InquireWaterBill") is not None:
        acct_el = root.find(".//AccountNo")
        acct = (acct_el.text or "WATER-001").strip() if acct_el is not None else "WATER-001"
        due = DEFAULT_BILLS.get(acct, Decimal("120.00"))
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
            "<soap:Body><InquireWaterBillResponse>"
            f"<AccountNo>{acct}</AccountNo><AmountDue>{due:.2f}</AmountDue>"
            "<SubscriberName>Sara Ahmed</SubscriberName>"
            f"<InquiryId>AQUA-INQ-{acct}</InquiryId>"
            "</InquireWaterBillResponse></soap:Body></soap:Envelope>"
        )
        return Response(content=xml, media_type="application/xml")

    if "QueryWaterPayment" in action or root.find(".//QueryWaterPayment") is not None:
        ref_el = root.find(".//ExternalRef")
        ref = (ref_el.text or "").strip() if ref_el is not None else ""
        rec = RECORDED_PAYMENTS.get(ref)
        status = rec["status"] if rec else "PENDING"
        bref = rec.get("biller_reference", "") if rec else ""
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
            "<soap:Body><QueryWaterPaymentResponse>"
            f"<Status>{status}</Status><ReceiptId>{bref}</ReceiptId>"
            "</QueryWaterPaymentResponse></soap:Body></soap:Envelope>"
        )
        return Response(content=xml, media_type="application/xml")

    # PayWaterBill
    ref_el = root.find(".//ExternalRef")
    acct_el = root.find(".//AccountNo")
    amt_el = root.find(".//Amount")
    ref = (ref_el.text or "").strip() if ref_el is not None else ""
    acct = (acct_el.text or "WATER-001").strip() if acct_el is not None else "WATER-001"
    paid_amt = Decimal((amt_el.text or "0.00").strip() if amt_el is not None else "0.00")
    due = DEFAULT_BILLS.get(acct, Decimal("120.00"))

    if paid_amt > due or acct == "WATER-FAIL":
        RECORDED_PAYMENTS[ref] = {"status": "REFUSED", "error_code": "ERR_AMOUNT_EXCEEDS_BILL"}
        fault_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
            "<soap:Body><soap:Fault>"
            "<faultcode>ERR_AMOUNT_EXCEEDS_BILL</faultcode>"
            f"<faultstring>Amount {paid_amt:.2f} EGP exceeds AquaCo water bill due {due:.2f} EGP.</faultstring>"
            "</soap:Fault></soap:Body></soap:Envelope>"
        )
        return Response(content=fault_xml, status_code=422, media_type="application/xml")

    receipt_id = f"AQUA-{uuid.uuid4().hex[:8].upper()}"
    RECORDED_PAYMENTS[ref] = {"status": "PAID", "biller_reference": receipt_id}
    ok_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
        "<soap:Body><PayWaterBillResponse>"
        f"<Status>PAID</Status><ReceiptId>{receipt_id}</ReceiptId>"
        "</PayWaterBillResponse></soap:Body></soap:Envelope>"
    )
    return Response(content=ok_xml, media_type="application/xml")


# ---------------------------------------------------------------------------
# 3. TopUpNet (REST / JSON Asynchronous — replies "accepted")
# ---------------------------------------------------------------------------


@app.post("/topupnet/inquire")
async def topupnet_inquire(payload: dict[str, Any]) -> Response:
    if FAULTS["topupnet_down"]:
        return JSONResponse(status_code=503, content={"error_code": "TOPUPNET_DOWN"})
    phone = str(payload.get("phone_number", "+201012345678"))
    return JSONResponse(
        content={
            "phone_number": phone,
            "suggested_amount": "50.00",
            "subscriber_name": "Prepaid Line",
            "inquiry_ref": f"TOP-INQ-{phone[-4:]}",
        }
    )


@app.post("/topupnet/topups")
async def topupnet_pay(payload: dict[str, Any]) -> Response:
    if FAULTS["topupnet_down"]:
        return JSONResponse(status_code=503, content={"error_code": "TOPUPNET_DOWN"})
    pay_ref = str(payload.get("payment_reference", ""))
    biller_ref = f"TOP-{uuid.uuid4().hex[:8].upper()}"
    RECORDED_PAYMENTS[pay_ref] = {"status": "accepted", "biller_reference": biller_ref}
    return JSONResponse(
        status_code=202,
        content={"status": "accepted", "biller_reference": biller_ref},
    )


@app.get("/topupnet/topups/{payment_reference}")
async def topupnet_query(payment_reference: str) -> Response:
    rec = RECORDED_PAYMENTS.get(payment_reference)
    if not rec:
        return JSONResponse(status_code=404, content={"status": "pending"})
    return JSONResponse(content=rec)


# ---------------------------------------------------------------------------
# 4. Simulated SMS & Push Gateways (Hard Case #5 fault-injectable)
# ---------------------------------------------------------------------------


@app.post("/notifications/sms")
async def mock_sms_gateway(payload: dict[str, Any]) -> Response:
    if FAULTS["sms_down"]:
        return JSONResponse(status_code=503, content={"error": "SMS_PROVIDER_OUTAGE"})
    return JSONResponse(content={"status": "SENT", "channel": "SMS", "to": payload.get("to")})


@app.post("/notifications/push")
async def mock_push_gateway(payload: dict[str, Any]) -> Response:
    if FAULTS["push_down"]:
        return JSONResponse(status_code=503, content={"error": "PUSH_PROVIDER_OUTAGE"})
    return JSONResponse(content={"status": "SENT", "channel": "PUSH", "to": payload.get("to")})
