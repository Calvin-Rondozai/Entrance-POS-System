import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_email(addr: str) -> bool:
    return bool(addr) and bool(EMAIL_RE.match(addr.strip()))


def _currency_sym(currency: str) -> str:
    return "$" if currency == "USD" else currency


def build_receipt_email_html(doc, settings: dict, doc_type: str = "receipt") -> str:
    currency = settings.get("currency", "USD")
    sym = _currency_sym(currency)
    is_quote = doc_type == "quotation"
    company = settings.get("store_name", "Entracte Solutions")
    rows = "".join(
        f"<tr><td style='padding:4px 8px'>{item.quantity} x {item.product_name}</td>"
        f"<td style='padding:4px 8px;text-align:right'>{sym}{item.line_total:.2f}</td></tr>"
        for item in doc.items
    )
    ref = getattr(doc, "quote_number", None) if is_quote else getattr(doc, "order_number", None)
    title = "Quotation" if is_quote else "Receipt"
    return f"""
    <div style="font-family:Arial,Helvetica,sans-serif;max-width:480px;margin:0 auto;color:#1a1a1a">
      <h2 style="margin-bottom:4px">{company}</h2>
      <p style="color:#666;margin-top:0">{title} &middot; {ref or ""}</p>
      <table style="width:100%;border-collapse:collapse;margin:16px 0">{rows}</table>
      <table style="width:100%;border-top:1px solid #ddd;padding-top:8px">
        <tr><td>Subtotal</td><td style="text-align:right">{sym}{doc.subtotal:.2f}</td></tr>
        <tr><td>Tax</td><td style="text-align:right">{sym}{doc.tax_amount:.2f}</td></tr>
        <tr><td style="font-weight:700;font-size:16px">Total</td><td style="text-align:right;font-weight:700;font-size:16px">{sym}{doc.total:.2f}</td></tr>
      </table>
      <p style="color:#666;font-size:13px;margin-top:24px">{settings.get("receipt_footer", "Thank you for your business!")}</p>
    </div>
    """


def send_email(settings: dict, to_addr: str, subject: str, html_body: str) -> None:
    host = settings.get("smtp_host")
    port = int(settings.get("smtp_port") or 587)
    user = settings.get("smtp_user")
    password = settings.get("smtp_password")
    from_addr = settings.get("smtp_from") or user
    use_tls = str(settings.get("smtp_use_tls", "true")).lower() in ("true", "1", "yes")

    if not host or not from_addr:
        raise ValueError("Email is not configured. Set SMTP settings first.")
    if not is_valid_email(to_addr):
        raise ValueError("Invalid recipient email address.")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(host, port, timeout=15) as server:
        if use_tls:
            server.starttls()
        if user and password:
            server.login(user, password)
        server.sendmail(from_addr, [to_addr], msg.as_string())
