"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiEnabled, apiRequest } from "../lib/api";

type Group = { id: string; name: string; area: string; join_code: string };
type Order = {
  id: string;
  title: string;
  status: string;
  can_manage: boolean;
  min_total_qty: number;
  cutoff_at: string;
  delivery_fee: number;
  delivery_date: string | null;
  delivery_location: string;
  supplier_name: string;
  refund_terms: string;
  tiers: { min_qty: number; unit_price: number }[];
  items: { id: string; member_id: string; item_name: string; quantity: number; unit_price: number }[];
};
type Summary = { status: string; total_quantity: number; min_total_qty: number; progress: number; effective_unit_price: number | null; delivery_fee: number; members: { member_id: string; items_total: number; delivery_share: number; payable: number }[]; total: number };

function messageFrom(error: unknown) {
  return error instanceof Error ? error.message : "Could not load group buying data.";
}

export function GroupBuyingWorkspace({ signedIn, role, onSignIn }: { signedIn: boolean; role: string; onSignIn: () => void }) {
  const [groups, setGroups] = useState<Group[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState("");
  const [orderId, setOrderId] = useState("");
  const [order, setOrder] = useState<Order | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    if (!apiEnabled() || !signedIn) return;
    let active = true;
    void apiRequest<{ items: Group[] }>("/groups")
      .then((result) => {
        if (active) {
          setGroups(result.items);
          setSelectedGroupId((current) => result.items.some((group) => group.id === current) ? current : result.items[0]?.id ?? "");
        }
      })
      .catch((requestError: unknown) => {
        if (active) setError(messageFrom(requestError));
      });
    return () => { active = false; };
  }, [signedIn]);

  async function loadOrder(id: string) {
    setBusy("order");
    setError("");
    try {
      const [orderResult, summaryResult] = await Promise.all([
        apiRequest<Order>(`/group-orders/${id}`),
        apiRequest<Summary>(`/group-orders/${id}/summary`),
      ]);
      setOrder(orderResult);
      setSummary(summaryResult);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function createGroup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("group");
    setError("");
    try {
      const result = await apiRequest<Group>("/groups", {
        method: "POST",
        body: JSON.stringify({ name: String(form.get("name")), area: String(form.get("area")) }),
      });
      setGroups((current) => [result, ...current]);
      setSelectedGroupId(result.id);
      setNotice(`Group created. Join code: ${result.join_code}`);
      formElement.reset();
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function joinGroup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("join");
    try {
      const result = await apiRequest<{ id: string; name: string }>("/groups/join", {
        method: "POST",
        body: JSON.stringify({ join_code: String(form.get("join_code")) }),
      });
      setNotice(`Joined ${result.name}.`);
      formElement.reset();
      setSelectedGroupId(result.id);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function createOrder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn || !selectedGroupId) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const tiers = String(form.get("tiers") ?? "").split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line) => {
      const [minQty, unitPrice] = line.split("|").map((value) => value.trim());
      return { min_qty: Number(minQty), unit_price: Number(unitPrice) };
    });
    setBusy("create-order");
    setError("");
    try {
      const result = await apiRequest<{ id: string }>(`/groups/${selectedGroupId}/orders`, {
        method: "POST",
        body: JSON.stringify({
          title: String(form.get("title")),
          min_total_qty: Number(form.get("min_total_qty")),
          cutoff_at: new Date(String(form.get("cutoff_at"))).toISOString(),
          delivery_fee: Number(form.get("delivery_fee") || 0),
          delivery_date: String(form.get("delivery_date")) ? new Date(String(form.get("delivery_date"))).toISOString() : null,
          delivery_location: String(form.get("delivery_location") ?? ""),
          supplier_name: String(form.get("supplier_name") ?? ""),
          refund_terms: String(form.get("refund_terms") ?? ""),
          tiers,
        }),
      });
      setOrderId(result.id);
      setNotice("Group order created.");
      await loadOrder(result.id);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function addItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!orderId) return;
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("item");
    try {
      await apiRequest(`/group-orders/${orderId}/items`, {
        method: "POST",
        body: JSON.stringify({ item_name: String(form.get("item_name")), quantity: Number(form.get("quantity")), unit_price: Number(form.get("unit_price")) }),
      });
      setNotice("Member quantity added.");
      formElement.reset();
      await loadOrder(orderId);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function updateStatus(status: string) {
    if (!orderId) return;
    setBusy("status");
    try {
      await apiRequest(`/group-orders/${orderId}/status`, { method: "PATCH", body: JSON.stringify({ status }) });
      setNotice(`Order status: ${status}.`);
      await loadOrder(orderId);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function mockPayment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!orderId) return;
    const form = new FormData(event.currentTarget);
    setBusy("payment");
    try {
      await apiRequest(`/group-orders/${orderId}/payments/mock`, { method: "POST", body: JSON.stringify({ amount: Number(form.get("amount")) }) });
      setNotice("Mock payment recorded.");
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="group-buying-workspace">
      <div className="heading-row"><div><p className="eyebrow">Cooperative buying · 102</p><h1 className="page-heading serif">Pool an order, share the savings.</h1><p className="subheading">Create or join a neighbourhood group, add quantities, and see exact member totals.</p></div></div>
      {!signedIn && <div className="empty-state"><strong>Sign in to manage cooperative orders.</strong><button className="primary-button" type="button" onClick={onSignIn}>Sign in</button></div>}
      {signedIn && (
        <>
          {error && <div className="notice-panel" role="alert"><p className="notice-text">{error}</p></div>}
          {notice && <div className="notice-panel" role="status"><p className="notice-text">{notice}</p></div>}
          <div className="content-columns">
            <section>
              <h2 className="section-title">Create or join a group</h2>
              <form onSubmit={createGroup}><div className="field-group"><label className="field-label" htmlFor="group-name">Group name</label><input id="group-name" className="field-input" name="name" required /></div><div className="field-group"><label className="field-label" htmlFor="group-area">Area</label><input id="group-area" className="field-input" name="area" required /></div><button className="primary-button" type="submit" disabled={busy === "group"}>Create group</button></form>
              <form onSubmit={joinGroup} style={{ marginTop: 20 }}><div className="field-group"><label className="field-label" htmlFor="join-code">Join code</label><input id="join-code" className="field-input" name="join_code" required /></div><button className="quiet-button" type="submit" disabled={busy === "join"}>Join group</button></form>
            </section>
            <section>
              <h2 className="section-title">Your groups</h2>
              <div className="field-group"><label className="field-label" htmlFor="selected-group">Selected group</label><select id="selected-group" className="field-select" value={selectedGroupId} onChange={(event) => setSelectedGroupId(event.target.value)}>{groups.map((group) => <option key={group.id} value={group.id}>{group.name} · {group.area}</option>)}</select></div>
              {groups.map((group) => <p className="notice-text" key={group.id}>{group.name}: join code {group.join_code}</p>)}
            </section>
          </div>
          {role === "shop_owner" && selectedGroupId && (
            <section style={{ marginTop: 28 }}>
              <h2 className="section-title">Create a pooled order</h2>
              <form onSubmit={createOrder}><div className="listing-grid"><label className="field-group"><span className="field-label">Title</span><input className="field-input" name="title" required /></label><label className="field-group"><span className="field-label">Minimum total quantity</span><input className="field-input" name="min_total_qty" type="number" min="0.01" step="any" required /></label><label className="field-group"><span className="field-label">Cutoff</span><input className="field-input" name="cutoff_at" type="datetime-local" required /></label><label className="field-group"><span className="field-label">Delivery fee</span><input className="field-input" name="delivery_fee" type="number" min="0" step="0.01" defaultValue="0" /></label><label className="field-group"><span className="field-label">Delivery date</span><input className="field-input" name="delivery_date" type="datetime-local" /></label><label className="field-group"><span className="field-label">Delivery location</span><input className="field-input" name="delivery_location" /></label><label className="field-group"><span className="field-label">Supplier</span><input className="field-input" name="supplier_name" /></label></div><label className="field-group"><span className="field-label">Refund terms</span><textarea className="field-textarea" name="refund_terms" /></label><label className="field-group"><span className="field-label">Price tiers (one per line: minimum qty | unit price)</span><textarea className="field-textarea" name="tiers" placeholder={"5 | 48\n10 | 45"} /></label><button className="primary-button" type="submit" disabled={busy === "create-order"}>Create order</button></form>
            </section>
          )}
          {orderId && order && summary && (
            <section style={{ marginTop: 28 }}>
              <div className="section-head"><h2 className="section-title">{order.title}</h2><span className="badge">{order.status}</span></div>
              <div className="metric-grid"><div className="metric"><div className="metric-value">{summary.progress}%</div><div className="metric-label">MOQ progress</div></div><div className="metric"><div className="metric-value">{summary.total_quantity}</div><div className="metric-label">Total quantity</div></div><div className="metric"><div className="metric-value">₹{summary.effective_unit_price ?? "—"}</div><div className="metric-label">Effective unit price</div></div><div className="metric"><div className="metric-value">₹{summary.total.toLocaleString("en-IN")}</div><div className="metric-label">Member total</div></div></div>
              {order.status === "open" && <form onSubmit={addItem}><div className="listing-grid"><label className="field-group"><span className="field-label">Item</span><input className="field-input" name="item_name" required /></label><label className="field-group"><span className="field-label">Quantity</span><input className="field-input" name="quantity" type="number" min="0.01" step="any" required /></label><label className="field-group"><span className="field-label">Base unit price</span><input className="field-input" name="unit_price" type="number" min="0.01" step="0.01" required /></label></div><button className="quiet-button" type="submit" disabled={busy === "item"}>Add member quantity</button></form>}
              {order.status !== "open" && <p className="notice-text">This order is no longer accepting member quantities.</p>}
              {order.can_manage && <div className="inline-row" style={{ flexWrap: "wrap", marginTop: 16 }}>
                {order.status === "open" && <button className="quiet-button" type="button" disabled={busy === "status"} onClick={() => void updateStatus("locked")}>Lock order</button>}
                {order.status === "locked" && summary.total_quantity >= order.min_total_qty && <button className="quiet-button" type="button" disabled={busy === "status"} onClick={() => void updateStatus("confirmed")}>Confirm MOQ</button>}
                {order.status === "locked" && summary.total_quantity < order.min_total_qty && <button className="quiet-button" type="button" disabled={busy === "status"} onClick={() => void updateStatus("cancelled")}>Cancel: MOQ not met</button>}
                {order.status === "confirmed" && <button className="quiet-button" type="button" disabled={busy === "status"} onClick={() => void updateStatus("ordered")}>Mark ordered</button>}
                {order.status === "ordered" && <button className="quiet-button" type="button" disabled={busy === "status"} onClick={() => void updateStatus("delivered")}>Mark delivered</button>}
                {order.status === "delivered" && <button className="quiet-button" type="button" disabled={busy === "status"} onClick={() => void updateStatus("closed")}>Close order</button>}
              </div>}
              <div className="plain-list">{summary.members.map((member) => <div className="plain-row" key={member.member_id}><div><div className="item-name">Member {member.member_id.slice(0, 8)}</div><div className="item-detail">Items ₹{member.items_total} + delivery ₹{member.delivery_share}</div></div><strong>₹{member.payable.toLocaleString("en-IN")}</strong></div>)}</div>
              {(order.status === "confirmed" || order.status === "ordered") && <form onSubmit={mockPayment} style={{ marginTop: 18 }}><div className="field-group"><label className="field-label" htmlFor="group-payment">Mock payment amount</label><input id="group-payment" className="field-input" name="amount" type="number" min="0.01" step="0.01" required /></div><button className="quiet-button" type="submit" disabled={busy === "payment"}>Record mock payment</button></form>}
            </section>
          )}
        </>
      )}
    </div>
  );
}
