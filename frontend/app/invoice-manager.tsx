"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { apiEnabled, apiRequest } from "../lib/api";

type InvoiceClient = {
  id: string;
  name: string;
  phone: string;
  email: string;
  address: string;
  gstin: string;
};

type InvoiceLine = {
  id: string;
  description: string;
  quantity: number;
  unit: string;
  unit_price: number;
  line_total: number;
};

type Invoice = {
  id: string;
  number: string;
  total: number;
  paid_amount: number;
  amount_due: number;
  status: string;
  due_date: string;
  subtotal: number;
  tax: number;
  discount: number;
  notes: string;
  public_token: string;
  client: InvoiceClient | null;
  items: InvoiceLine[];
};

type InvoiceContact = {
  clientId: string;
  name: string;
  phone: string;
  email: string;
  address: string;
  gstin: string;
};

const money = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Date unavailable" : date.toLocaleDateString("en-IN");
}

function isOverdue(invoice: Invoice) {
  if (["paid", "cancelled"].includes(invoice.status.toLowerCase())) return false;
  const due = new Date(invoice.due_date);
  if (Number.isNaN(due.getTime())) return false;
  const dueDay = new Date(due.getFullYear(), due.getMonth(), due.getDate());
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return dueDay < today;
}

function shareLinks(invoice: Invoice, contact: InvoiceContact) {
  const message = `Hello ${contact.name}, invoice ${invoice.number} for ${money.format(invoice.total)} is due ${formatDate(invoice.due_date)}.`;
  const digits = contact.phone.replace(/\D/g, "");
  const whatsappNumber = digits.length === 10 ? `91${digits}` : digits;
  return {
    whatsapp: whatsappNumber ? `https://wa.me/${whatsappNumber}?text=${encodeURIComponent(message)}` : "",
    email: contact.email
      ? `mailto:${contact.email}?subject=${encodeURIComponent(`Invoice ${invoice.number}`)}&body=${encodeURIComponent(message)}`
      : "",
    public: process.env.NEXT_PUBLIC_API_URL
      ? `${process.env.NEXT_PUBLIC_API_URL.replace(/\/$/, "")}/public/invoices/${invoice.public_token}`
      : "",
  };
}

function InvoiceManagerView({ signedIn, onSignIn }: { signedIn: boolean; onSignIn: () => void }) {
  const apiConfigured = apiEnabled();
  const [clients, setClients] = useState<InvoiceClient[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [invoiceContacts, setInvoiceContacts] = useState<Record<string, InvoiceContact>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [savingClient, setSavingClient] = useState(false);
  const [savingInvoice, setSavingInvoice] = useState(false);
  const [payingInvoiceId, setPayingInvoiceId] = useState("");
  const [selectedInvoiceId, setSelectedInvoiceId] = useState("");
  const [reloadCount, setReloadCount] = useState(0);

  const [clientName, setClientName] = useState("");
  const [clientPhone, setClientPhone] = useState("");
  const [clientEmail, setClientEmail] = useState("");
  const [clientAddress, setClientAddress] = useState("");
  const [clientGstin, setClientGstin] = useState("");
  const [clientId, setClientId] = useState("");
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [subtotal, setSubtotal] = useState("");
  const [tax, setTax] = useState("0");
  const [discount, setDiscount] = useState("0");
  const [lineItemsText, setLineItemsText] = useState("");
  const [notes, setNotes] = useState("");
  const [reminderAt, setReminderAt] = useState("");
  const [reminderTone, setReminderTone] = useState("friendly");
  const [reminderMessage, setReminderMessage] = useState("");

  const selectedInvoice = invoices.find((invoice) => invoice.id === selectedInvoiceId);
  const unpaidInvoices = invoices.filter((invoice) => !["paid", "cancelled"].includes(invoice.status.toLowerCase()));
  const outstandingTotal = unpaidInvoices.reduce((total, invoice) => total + invoice.amount_due, 0);
  const overdueCount = invoices.filter(isOverdue).length;
  const sortedClients = useMemo(() => [...clients].sort((a, b) => a.name.localeCompare(b.name)), [clients]);

  useEffect(() => {
    if (!signedIn) return;

    if (!apiEnabled()) return;

    let active = true;
    void Promise.all([
      apiRequest<{ items: InvoiceClient[] }>("/invoices/clients"),
      apiRequest<{ items: Invoice[] }>("/invoices"),
    ]).then(([clientResult, invoiceResult]) => {
      if (!active) return;
      setClients(clientResult.items);
      setInvoices(invoiceResult.items);
      setInvoiceContacts(Object.fromEntries(invoiceResult.items.flatMap((invoice) => invoice.client ? [[invoice.id, {
        clientId: invoice.client.id,
        name: invoice.client.name,
        phone: invoice.client.phone,
        email: invoice.client.email,
        address: invoice.client.address,
        gstin: invoice.client.gstin,
      }]] : [])));
      setClientId((current) => clientResult.items.some((client) => client.id === current)
        ? current
        : clientResult.items[0]?.id ?? "");
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "Could not load invoices and clients.");
    }).finally(() => {
      if (active) setLoading(false);
    });

    return () => { active = false; };
  }, [signedIn, reloadCount]);

  async function createClient(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    setSavingClient(true);
    try {
      const result = await apiRequest<{ id: string; name: string }>("/invoices/clients", {
        method: "POST",
        body: JSON.stringify({ name: clientName.trim(), phone: clientPhone.trim(), email: clientEmail.trim(), address: clientAddress.trim(), gstin: clientGstin.trim() }),
      });
      const client = {
        id: result.id,
        name: result.name,
        phone: clientPhone.trim(),
        email: clientEmail.trim(),
        address: clientAddress.trim(),
        gstin: clientGstin.trim(),
      };
      setClients((current) => [...current.filter((item) => item.id !== client.id), client]);
      setClientId(client.id);
      setClientName("");
      setClientPhone("");
      setClientEmail("");
      setClientAddress("");
      setClientGstin("");
      setNotice(`${client.name} was added to your clients.`);
    } catch (requestError: unknown) {
      setError(requestError instanceof Error ? requestError.message : "Could not create the client.");
    } finally {
      setSavingClient(false);
    }
  }

  async function createInvoice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    const selectedClient = clients.find((client) => client.id === clientId);
    const items = lineItemsText
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const [description, quantity, unit, unitPrice] = line.split("|").map((value) => value.trim());
        return { description, quantity: Number(quantity), unit: unit || "pieces", unit_price: Number(unitPrice) };
      });
    if (items.some((item) => !item.description || !Number.isFinite(item.quantity) || item.quantity <= 0 || !Number.isFinite(item.unit_price) || item.unit_price < 0)) {
      setError("Line items must use: description | quantity | unit | unit price.");
      return;
    }
    const amount = items.length ? items.reduce((total, item) => total + item.quantity * item.unit_price, 0) : Number(subtotal);
    const taxAmount = Number(tax);
    const discountAmount = Number(discount);
    if (!selectedClient) {
      setError("Choose a client before creating an invoice.");
      return;
    }
    if (![amount, taxAmount, discountAmount].every(Number.isFinite) || amount < 0 || taxAmount < 0 || discountAmount < 0) {
      setError("Subtotal, tax, and discount must be valid non-negative amounts.");
      return;
    }
    if (discountAmount > amount) {
      setError("Discount cannot be greater than the subtotal.");
      return;
    }
    const parsedDueDate = new Date(`${dueDate}T23:59:59`);
    if (!dueDate || Number.isNaN(parsedDueDate.getTime())) {
      setError("Choose a valid invoice due date.");
      return;
    }

    setSavingInvoice(true);
    try {
      const result = await apiRequest<Invoice>("/invoices", {
        method: "POST",
        body: JSON.stringify({
          client_id: selectedClient.id,
          number: invoiceNumber.trim(),
          due_date: parsedDueDate.toISOString(),
          subtotal: amount,
          tax: taxAmount,
          discount: discountAmount,
          notes: notes.trim(),
          items,
        }),
      });
      const invoice = { ...result, due_date: parsedDueDate.toISOString() };
      setInvoices((current) => [...current, invoice].sort((a, b) => a.due_date.localeCompare(b.due_date)));
      setInvoiceContacts((current) => ({
        ...current,
        [invoice.id]: {
          clientId: selectedClient.id,
          name: selectedClient.name,
          phone: selectedClient.phone,
          email: selectedClient.email,
          address: selectedClient.address,
          gstin: selectedClient.gstin,
        },
      }));
      setSelectedInvoiceId(invoice.id);
      setInvoiceNumber("");
      setSubtotal("");
      setTax("0");
      setDiscount("0");
      setLineItemsText("");
      setNotes("");
      setNotice(`Invoice ${invoice.number} was created.`);
    } catch (requestError: unknown) {
      setError(requestError instanceof Error ? requestError.message : "Could not create the invoice.");
    } finally {
      setSavingInvoice(false);
    }
  }

  async function markAsPaid(invoice: Invoice) {
    if (invoice.amount_due <= 0) return;
    setError("");
    setNotice("");
    setPayingInvoiceId(invoice.id);
    try {
      const result = await apiRequest<{ ok: boolean; mock: boolean; invoice_status: string; amount_due: number }>(
        `/invoices/${encodeURIComponent(invoice.id)}/payments?amount=${encodeURIComponent(String(invoice.amount_due))}`,
        { method: "POST" },
      );
      setInvoices((current) => current.map((item) => item.id === invoice.id ? {
        ...item,
        status: result.invoice_status,
        paid_amount: item.total - result.amount_due,
        amount_due: result.amount_due,
      } : item));
      setNotice(result.invoice_status === "paid"
        ? `Invoice ${invoice.number} marked paid using the mock payment flow.`
        : `Partial payment recorded for invoice ${invoice.number}.`);
    } catch (requestError: unknown) {
      setError(requestError instanceof Error ? requestError.message : "Could not record the payment.");
    } finally {
      setPayingInvoiceId("");
    }

  }

  async function createReminder() {
    if (!selectedInvoice) return;
    if (!reminderAt || !reminderMessage.trim()) {
      setError("Choose a reminder date and enter a message.");
      return;
    }
    setError("");
    setNotice("");
    try {
      await apiRequest(`/invoices/${selectedInvoice.id}/reminders`, {
        method: "POST",
        body: JSON.stringify({
          scheduled_at: new Date(reminderAt).toISOString(),
          tone: reminderTone,
          message: reminderMessage.trim(),
        }),
      });
      setReminderAt("");
      setReminderMessage("");
      setNotice("Invoice reminder scheduled.");
    } catch (requestError: unknown) {
      setError(requestError instanceof Error ? requestError.message : "Could not schedule the reminder.");
    }
  }

  async function markSent() {
    if (!selectedInvoice) return;
    setError("");
    try {
      const result = await apiRequest<Invoice>(`/invoices/${selectedInvoice.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: "sent" }),
      });
      setInvoices((current) => current.map((item) => item.id === selectedInvoice.id ? result : item));
      setNotice("Invoice marked sent.");
    } catch (requestError: unknown) {
      setError(requestError instanceof Error ? requestError.message : "Could not update the invoice.");
    }
  }

  function printInvoice() {
    if (selectedInvoice) window.print();
  }

  if (!signedIn) {
    return <section className="empty-state">
      <strong>Sign in to manage invoices.</strong>
      Your client list and invoices are private to your account.
      <div style={{ marginTop: 16 }}><button className="dark-button" type="button" onClick={onSignIn}>Sign in</button></div>
    </section>;
  }

  return <div className="invoice-manager-root">
    <style>{`@media print {
      body * { visibility: hidden !important; }
      .invoice-print, .invoice-print * { visibility: visible !important; }
      .invoice-print { position: absolute !important; inset: 0 auto auto 0 !important; width: 100% !important; border: 0 !important; box-shadow: none !important; background: white !important; color: black !important; }
      .invoice-print-actions { display: none !important; }
    }`}</style>
    <div className="heading-row">
      <div>
        <p className="eyebrow">Invoices · 94</p>
        <h1 className="page-heading serif">Invoice manager</h1>
        <p className="subheading">Create invoices, track due dates, and record mock payments.</p>
      </div>
      <button className="quiet-button" type="button" onClick={() => { setError(""); setLoading(true); setReloadCount((current) => current + 1); }} disabled={loading || !apiConfigured}>
        Refresh
      </button>
    </div>

    {(error || !apiConfigured) && <div className="notice-panel" role="alert"><p className="notice-text">{error || "The invoice service is not configured. Connect the API to manage invoices."}</p></div>}
    {notice && <div className="notice-panel" role="status"><p className="notice-text">{notice}</p></div>}

    {loading && apiConfigured ? <div className="empty-state" role="status"><strong>Loading invoices…</strong>Fetching your clients and invoice list.</div> : <>
      <div className="content-columns" style={{ marginBottom: 28 }}>
        <section className="plain-list" aria-label="Invoice overview">
          <div className="plain-row"><div><div className="item-name">Invoices</div><div className="item-detail">All invoices in your account</div></div><strong>{invoices.length}</strong></div>
          <div className="plain-row"><div><div className="item-name">Outstanding</div><div className="item-detail">{unpaidInvoices.length} unpaid</div></div><strong>{money.format(outstandingTotal)}</strong></div>
          <div className="plain-row"><div><div className="item-name">Overdue</div><div className="item-detail">Past due and not marked paid</div></div><strong>{overdueCount}</strong></div>
        </section>
        <section className="notice-panel">
          <h2 className="notice-title">Payment note</h2>
          <p className="notice-text">Marking an invoice paid uses the backend&apos;s mock-payment endpoint. It does not collect real money.</p>
        </section>
      </div>

      <div className="content-columns">
        <section>
          <div className="section-head"><h2 className="section-title">Your invoices</h2></div>
          {invoices.length ? <div className="plain-list">
            {invoices.map((invoice) => {
              const overdue = isOverdue(invoice);
              const paid = invoice.status.toLowerCase() === "paid";
              const contact = invoiceContacts[invoice.id];
              return <article className="plain-row" key={invoice.id}>
                <div style={{ minWidth: 0 }}>
                  <div className="item-name">Invoice {invoice.number}</div>
                  <div className="item-detail">{money.format(invoice.total)} total · {money.format(invoice.amount_due)} due · Due {formatDate(invoice.due_date)}</div>
                  {contact && <div className="item-detail">Client: {contact.name}</div>}
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "end", alignItems: "center", gap: 7 }}>
                  <span className="badge" style={overdue ? { background: "#fbe4dc", color: "#8a3423" } : paid ? { background: "#e3efdf", color: "#315b3b" } : undefined}>
                    {overdue ? "OVERDUE" : invoice.status.toUpperCase()}
                  </span>
                  <button className="quiet-button" type="button" onClick={() => setSelectedInvoiceId(invoice.id)}>View / print</button>
                  {["sent", "viewed", "partially_paid", "overdue"].includes(invoice.status.toLowerCase()) && invoice.amount_due > 0 && <button className="quiet-button" type="button" disabled={payingInvoiceId === invoice.id} onClick={() => void markAsPaid(invoice)}>
                    {payingInvoiceId === invoice.id ? "Recording…" : "Mark paid (mock)"}
                  </button>}
                </div>
              </article>;
            })}
          </div> : <div className="empty-state"><strong>No invoices yet.</strong>Create a client and your first invoice using the forms.</div>}

          {selectedInvoice && <section className="invoice-print notice-panel" style={{ marginTop: 24, border: "1px solid var(--line)", borderLeft: "3px solid var(--forest)", borderRadius: 7, padding: 22 }} aria-label="Invoice preview">
            <div className="invoice-print-actions" style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 12, marginBottom: 18 }}>
              <h2 className="section-title" style={{ margin: 0 }}>Print preview</h2>
              <div style={{ display: "flex", gap: 8 }}>
                <button className="dark-button" type="button" onClick={printInvoice}>Print invoice</button>
                <button className="quiet-button" type="button" onClick={() => setSelectedInvoiceId("")}>Close</button>
              </div>
            </div>
            <p className="eyebrow">INVOICE</p>
            <h2 className="page-heading serif">{selectedInvoice.number}</h2>
            <div className="plain-row">
              <div>
                <div className="item-name">Bill to</div>
                <div className="item-detail">{invoiceContacts[selectedInvoice.id]?.name ?? "Client details unavailable"}</div>
                {invoiceContacts[selectedInvoice.id]?.phone && <div className="item-detail">{invoiceContacts[selectedInvoice.id].phone}</div>}
                {invoiceContacts[selectedInvoice.id]?.email && <div className="item-detail">{invoiceContacts[selectedInvoice.id].email}</div>}
                {invoiceContacts[selectedInvoice.id]?.address && <div className="item-detail">{invoiceContacts[selectedInvoice.id].address}</div>}
                {invoiceContacts[selectedInvoice.id]?.gstin && <div className="item-detail">GSTIN: {invoiceContacts[selectedInvoice.id].gstin}</div>}
              </div>
              <div style={{ textAlign: "right" }}>
                <div className="item-name">Due date</div>
                <div className="item-detail">{formatDate(selectedInvoice.due_date)}</div>
                <div className="item-name" style={{ marginTop: 12 }}>Status</div>
                <div className="item-detail">{isOverdue(selectedInvoice) ? "Overdue" : selectedInvoice.status}</div>
              </div>
            </div>
            {selectedInvoice.items.length > 0 && <div className="plain-list" style={{ marginTop: 16 }}>{selectedInvoice.items.map((item) => <div className="plain-row" key={item.id}><div><div className="item-name">{item.description}</div><div className="item-detail">{item.quantity} {item.unit} × {money.format(item.unit_price)}</div></div><strong>{money.format(item.line_total)}</strong></div>)}</div>}
            <div className="plain-row"><strong>Balance due</strong><strong>{money.format(selectedInvoice.amount_due)}</strong></div>
            {selectedInvoice.notes && <p className="notice-text">{selectedInvoice.notes}</p>}
            <div className="invoice-print-actions" style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 16 }}>
              {selectedInvoice.status.toLowerCase() === "draft" && <button className="quiet-button" type="button" onClick={() => void markSent()}>Mark sent</button>}
            </div>
            {["sent", "viewed", "partially_paid", "overdue"].includes(selectedInvoice.status.toLowerCase()) && <div className="notice-panel" style={{ marginTop: 18 }}>
              <h3 className="notice-title">Schedule a reminder</h3>
              <div className="field-group"><label className="field-label" htmlFor="reminder-at">Send on</label><input id="reminder-at" className="field-input" type="datetime-local" value={reminderAt} onChange={(event) => setReminderAt(event.target.value)} /></div>
              <div className="field-group"><label className="field-label" htmlFor="reminder-tone">Tone</label><select id="reminder-tone" className="field-select" value={reminderTone} onChange={(event) => setReminderTone(event.target.value)}><option value="friendly">Friendly</option><option value="formal">Formal</option><option value="firm">Firm</option></select></div>
              <div className="field-group"><label className="field-label" htmlFor="reminder-message">Message</label><textarea id="reminder-message" className="field-textarea" value={reminderMessage} onChange={(event) => setReminderMessage(event.target.value)} minLength={5} maxLength={3000} /></div>
              <button className="quiet-button" type="button" onClick={() => void createReminder()}>Schedule reminder</button>
            </div>}
            {invoiceContacts[selectedInvoice.id] && (() => {
              const links = shareLinks(selectedInvoice, invoiceContacts[selectedInvoice.id]);
              return <div className="invoice-print-actions" style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 16 }}>
                {links.whatsapp && <a className="quiet-button" href={links.whatsapp} target="_blank" rel="noreferrer">Share by WhatsApp</a>}
                {links.email && <a className="quiet-button" href={links.email}>Share by email</a>}
                {links.public && <a className="quiet-button" href={links.public} target="_blank" rel="noreferrer">Open public invoice</a>}
              </div>;
            })()}
            {!invoiceContacts[selectedInvoice.id] && <p className="notice-text">Contact details are unavailable for older invoices because the invoice list endpoint does not include client information.</p>}
          </section>}
        </section>

        <div>
          <section>
            <div className="section-head"><h2 className="section-title">Add a client</h2></div>
            <form onSubmit={createClient}>
              <div className="field-group"><label className="field-label" htmlFor="invoice-client-name">Client name</label><input id="invoice-client-name" className="field-input" value={clientName} onChange={(event) => setClientName(event.target.value)} minLength={2} maxLength={160} autoComplete="name" required /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-client-phone">Phone (optional)</label><input id="invoice-client-phone" className="field-input" type="tel" value={clientPhone} onChange={(event) => setClientPhone(event.target.value)} maxLength={20} autoComplete="tel" /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-client-email">Email (optional)</label><input id="invoice-client-email" className="field-input" type="email" value={clientEmail} onChange={(event) => setClientEmail(event.target.value)} maxLength={160} autoComplete="email" /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-client-address">Address (optional)</label><textarea id="invoice-client-address" className="field-textarea" value={clientAddress} onChange={(event) => setClientAddress(event.target.value)} maxLength={500} /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-client-gstin">GSTIN (optional)</label><input id="invoice-client-gstin" className="field-input" value={clientGstin} onChange={(event) => setClientGstin(event.target.value)} maxLength={30} /></div>
              <button className="dark-button" type="submit" disabled={savingClient}>{savingClient ? "Saving…" : "Save client"}</button>
            </form>
          </section>

          <section style={{ marginTop: 30 }}>
            <div className="section-head"><h2 className="section-title">Create an invoice</h2></div>
            {!clients.length && <div className="empty-state" style={{ marginBottom: 16 }}>Add a client before creating an invoice.</div>}
            <form onSubmit={createInvoice}>
              <div className="field-group"><label className="field-label" htmlFor="invoice-client-select">Client</label><select id="invoice-client-select" className="field-select" value={clientId} onChange={(event) => setClientId(event.target.value)} required disabled={!clients.length}><option value="">Choose a client</option>{sortedClients.map((client) => <option key={client.id} value={client.id}>{client.name}</option>)}</select></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-number">Invoice number</label><input id="invoice-number" className="field-input" value={invoiceNumber} onChange={(event) => setInvoiceNumber(event.target.value)} minLength={1} maxLength={60} required /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-due-date">Due date</label><input id="invoice-due-date" className="field-input" type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} required /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-line-items">Line items (one per line: description | quantity | unit | unit price)</label><textarea id="invoice-line-items" className="field-textarea" value={lineItemsText} onChange={(event) => setLineItemsText(event.target.value)} placeholder={"Rice bags | 2 | bags | 500"} /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-subtotal">Subtotal (₹, use only without line items)</label><input id="invoice-subtotal" className="field-input" type="number" min="0" step="0.01" value={subtotal} onChange={(event) => setSubtotal(event.target.value)} required={!lineItemsText.trim()} /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-tax">Tax (₹)</label><input id="invoice-tax" className="field-input" type="number" min="0" step="0.01" value={tax} onChange={(event) => setTax(event.target.value)} /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-discount">Discount (₹)</label><input id="invoice-discount" className="field-input" type="number" min="0" max={subtotal || undefined} step="0.01" value={discount} onChange={(event) => setDiscount(event.target.value)} /></div>
              <div className="field-group"><label className="field-label" htmlFor="invoice-notes">Notes</label><textarea id="invoice-notes" className="field-textarea" value={notes} onChange={(event) => setNotes(event.target.value)} maxLength={3000} /></div>
              <p className="notice-text" style={{ marginBottom: 12 }}>Estimated total: {money.format(Math.max(0, Number(subtotal || 0) + Number(tax || 0) - Number(discount || 0)))}</p>
              <button className="dark-button" type="submit" disabled={savingInvoice || !clients.length}>{savingInvoice ? "Creating…" : "Create invoice"}</button>
            </form>
          </section>
        </div>
      </div>
    </>}
  </div>;
}

export function InvoiceManager({ signedIn, onSignIn }: { signedIn: boolean; onSignIn: () => void }) {
  return <InvoiceManagerView key={signedIn ? "signed-in" : "signed-out"} signedIn={signedIn} onSignIn={onSignIn} />;
}
