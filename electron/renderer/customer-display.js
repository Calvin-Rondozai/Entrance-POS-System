function esc(str) {
  return String(str ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function fmt(amount, currency) {
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency: currency || "USD" }).format(Number(amount || 0));
  } catch {
    return `$${Number(amount || 0).toFixed(2)}`;
  }
}

let successTimer = null;

function renderIdle(payload) {
  document.getElementById("cd-success").classList.add("hidden");
  document.getElementById("cd-idle").classList.remove("hidden");
  document.getElementById("cd-store-name").textContent = payload.storeName || "Entracte POS";

  const items = payload.items || [];
  const itemsEl = document.getElementById("cd-items");
  const emptyEl = document.getElementById("cd-empty");
  if (!items.length) {
    itemsEl.innerHTML = "";
    emptyEl.classList.remove("hidden");
  } else {
    emptyEl.classList.add("hidden");
    itemsEl.innerHTML = items.map((it) => `
      <div class="cd-item">
        <div><span class="cd-item-name">${esc(it.name)}</span><span class="cd-item-qty">x${it.quantity}</span></div>
        <div>${fmt(it.price * it.quantity, payload.currency)}</div>
      </div>`).join("");
  }
  document.getElementById("cd-subtotal").textContent = fmt(payload.subtotal, payload.currency);
  document.getElementById("cd-tax").textContent = fmt(payload.tax, payload.currency);
  document.getElementById("cd-total").textContent = fmt(payload.total, payload.currency);
}

function renderSuccess(payload) {
  document.getElementById("cd-idle").classList.add("hidden");
  document.getElementById("cd-success").classList.remove("hidden");
  document.getElementById("cd-success-amount").textContent = fmt(payload.total, payload.currency);
  clearTimeout(successTimer);
  successTimer = setTimeout(() => {
    renderIdle({ items: [], subtotal: 0, tax: 0, total: 0, currency: payload.currency, storeName: payload.storeName });
  }, 6000);
}

window.electronAPI?.onCustomerUpdate((payload) => {
  if (payload.status === "success") renderSuccess(payload);
  else renderIdle(payload);
});

renderIdle({ items: [] });
