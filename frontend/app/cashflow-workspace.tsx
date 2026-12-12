"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiEnabled, apiRequest } from "../lib/api";

type Transaction = { id: string; type: "income" | "expense"; amount: number; category: string; mode: string; occurred_on: string };
type Recurring = { id: string; name: string; type: "income" | "expense"; amount: number; category: string; next_due: string; frequency_days: number };
type Forecast = { days: number; opening_balance: number; projected_balance: number; avg_daily_income: number; avg_daily_expense: number; gap_days: string[]; daily: { date: string; income: number; expense: number; balance: number }[]; assumptions: string[] };

function messageFrom(error: unknown) {
  return error instanceof Error ? error.message : "Could not load cash-flow data.";
}

export function CashflowWorkspace({ signedIn, onSignIn }: { signedIn: boolean; onSignIn: () => void }) {
  const [tab, setTab] = useState<"Transactions" | "Recurring" | "Forecast">("Transactions");
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [recurring, setRecurring] = useState<Recurring[]>([]);
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [forecastDays, setForecastDays] = useState(30);
  const [summary, setSummary] = useState({ income: 0, expense: 0, balance: 0, recurring_count: 0, transaction_count: 0 });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    if (!apiEnabled() || !signedIn) return;
    let active = true;
    void Promise.resolve().then(() => {
      if (active) setLoading(true);
    });
    void Promise.all([
      apiRequest<{ items: Transaction[]; income: number; expense: number; balance: number }>("/cashflow/transactions"),
      apiRequest<{ items: Recurring[] }>("/cashflow/recurring"),
      apiRequest<typeof summary>("/cashflow/summary"),
    ]).then(([transactionResult, recurringResult, summaryResult]) => {
      if (!active) return;
      setTransactions(transactionResult.items);
      setRecurring(recurringResult.items);
      setSummary(summaryResult);
    }).catch((requestError: unknown) => {
      if (active) setError(messageFrom(requestError));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [signedIn]);

  useEffect(() => {
    if (!apiEnabled() || !signedIn || tab !== "Forecast") return;
    let active = true;
    void Promise.resolve().then(() => {
      if (active) setLoading(true);
    });
    void apiRequest<Forecast>(`/cashflow/forecast?days=${forecastDays}`)
      .then((result) => {
        if (active) setForecast(result);
      })
      .catch((requestError: unknown) => {
        if (active) setError(messageFrom(requestError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [forecastDays, signedIn, tab]);

  async function createTransaction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("transaction");
    setError("");
    setNotice("");
    try {
      await apiRequest("/cashflow/transactions", {
        method: "POST",
        body: JSON.stringify({
          type: String(form.get("type")),
          amount: Number(form.get("amount")),
          category: String(form.get("category")),
          mode: String(form.get("mode")),
          note: String(form.get("note") ?? ""),
        }),
      });
      setNotice("Transaction saved.");
      formElement.reset();
      const [transactionResult, summaryResult] = await Promise.all([
        apiRequest<{ items: Transaction[] }>("/cashflow/transactions"),
        apiRequest<typeof summary>("/cashflow/summary"),
      ]);
      setTransactions(transactionResult.items);
      setSummary(summaryResult);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function createRecurring(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("recurring");
    setError("");
    setNotice("");
    try {
      await apiRequest("/cashflow/recurring", {
        method: "POST",
        body: JSON.stringify({
          name: String(form.get("name")),
          type: String(form.get("type")),
          amount: Number(form.get("amount")),
          category: String(form.get("category")),
          next_due: new Date(String(form.get("next_due"))).toISOString(),
          frequency_days: Number(form.get("frequency_days")),
        }),
      });
      setNotice("Recurring bill saved.");
      formElement.reset();
      const [recurringResult, summaryResult] = await Promise.all([
        apiRequest<{ items: Recurring[] }>("/cashflow/recurring"),
        apiRequest<typeof summary>("/cashflow/summary"),
      ]);
      setRecurring(recurringResult.items);
      setSummary(summaryResult);
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="cashflow-workspace">
      <div className="heading-row"><div><p className="eyebrow">Microbusiness cash-flow · 93</p><h1 className="page-heading serif">Know where your cash is going.</h1><p className="subheading">Record income and expenses, plan recurring bills, and see projected cash gaps.</p></div></div>
      {!signedIn && <div className="empty-state"><strong>Sign in to use your cash-flow planner.</strong><button className="primary-button" type="button" onClick={onSignIn}>Sign in</button></div>}
      {signedIn && (
        <>
          {error && <div className="notice-panel" role="alert"><p className="notice-text">{error}</p></div>}
          {notice && <div className="notice-panel" role="status"><p className="notice-text">{notice}</p></div>}
          <div className="metric-grid">
            <div className="metric"><div className="metric-value">₹{summary.income.toLocaleString("en-IN")}</div><div className="metric-label">Income logged</div></div>
            <div className="metric"><div className="metric-value">₹{summary.expense.toLocaleString("en-IN")}</div><div className="metric-label">Expenses logged</div></div>
            <div className="metric"><div className="metric-value">₹{summary.balance.toLocaleString("en-IN")}</div><div className="metric-label">Current balance</div></div>
            <div className="metric"><div className="metric-value">{summary.recurring_count}</div><div className="metric-label">Recurring items</div></div>
          </div>
          <div className="tab-list" role="tablist" aria-label="Cash-flow sections">
            {(["Transactions", "Recurring", "Forecast"] as const).map((item) => <button key={item} role="tab" aria-selected={tab === item} className={tab === item ? "active" : ""} onClick={() => setTab(item)}>{item}</button>)}
          </div>
          {tab === "Transactions" && (
            <section>
              <form onSubmit={createTransaction}>
                <div className="listing-grid">
                  <label className="field-group"><span className="field-label">Type</span><select className="field-select" name="type"><option value="income">Income</option><option value="expense">Expense</option></select></label>
                  <label className="field-group"><span className="field-label">Amount</span><input className="field-input" name="amount" type="number" min="0.01" step="0.01" required /></label>
                  <label className="field-group"><span className="field-label">Category</span><input className="field-input" name="category" required /></label>
                  <label className="field-group"><span className="field-label">Mode</span><select className="field-select" name="mode"><option value="cash">Cash</option><option value="upi">UPI</option><option value="card">Card</option><option value="credit">Credit</option></select></label>
                </div>
                <label className="field-group"><span className="field-label">Note</span><input className="field-input" name="note" /></label>
                <button className="primary-button" type="submit" disabled={busy === "transaction"}>{busy === "transaction" ? "Saving…" : "Save transaction"}</button>
              </form>
              {loading && <p role="status">Loading transactions…</p>}
              <div className="plain-list">{transactions.map((item) => <div className="plain-row" key={item.id}><div><div className="item-name">{item.category} · {item.type}</div><div className="item-detail">{item.mode} · {new Date(item.occurred_on).toLocaleDateString("en-IN")}</div></div><strong>₹{item.amount.toLocaleString("en-IN")}</strong></div>)}</div>
            </section>
          )}
          {tab === "Recurring" && (
            <section>
              <form onSubmit={createRecurring}>
                <div className="listing-grid">
                  <label className="field-group"><span className="field-label">Name</span><input className="field-input" name="name" required /></label>
                  <label className="field-group"><span className="field-label">Type</span><select className="field-select" name="type"><option value="expense">Expense</option><option value="income">Income</option></select></label>
                  <label className="field-group"><span className="field-label">Amount</span><input className="field-input" name="amount" type="number" min="0.01" step="0.01" required /></label>
                  <label className="field-group"><span className="field-label">Category</span><input className="field-input" name="category" required /></label>
                  <label className="field-group"><span className="field-label">Next due</span><input className="field-input" name="next_due" type="datetime-local" required /></label>
                  <label className="field-group"><span className="field-label">Frequency (days)</span><input className="field-input" name="frequency_days" type="number" min="1" max="365" defaultValue="30" required /></label>
                </div>
                <button className="primary-button" type="submit" disabled={busy === "recurring"}>{busy === "recurring" ? "Saving…" : "Save recurring item"}</button>
              </form>
              <div className="plain-list">{recurring.map((item) => <div className="plain-row" key={item.id}><div><div className="item-name">{item.name}</div><div className="item-detail">{item.category} · every {item.frequency_days} days · due {new Date(item.next_due).toLocaleDateString("en-IN")}</div></div><strong>₹{item.amount.toLocaleString("en-IN")}</strong></div>)}</div>
            </section>
          )}
          {tab === "Forecast" && (
            <section>
              <div className="field-group"><label className="field-label" htmlFor="forecast-days">Forecast window</label><select id="forecast-days" className="field-select" value={forecastDays} onChange={(event) => setForecastDays(Number(event.target.value))}><option value="30">30 days</option><option value="60">60 days</option><option value="90">90 days</option></select></div>
              {loading && <p role="status">Calculating forecast…</p>}
              {forecast && (
                <>
                  <div className="metric-grid"><div className="metric"><div className="metric-value">₹{forecast.opening_balance.toLocaleString("en-IN")}</div><div className="metric-label">Opening balance</div></div><div className="metric"><div className="metric-value">₹{forecast.projected_balance.toLocaleString("en-IN")}</div><div className="metric-label">Projected balance</div></div><div className="metric"><div className="metric-value">{forecast.gap_days.length}</div><div className="metric-label">Cash-gap days</div></div></div>
                  {forecast.gap_days.length > 0 && <div className="notice-panel"><h2 className="notice-title">Cash gap projected</h2><p className="notice-text">The balance falls below ₹0 on {forecast.gap_days.join(", ")}. Collect due invoices or defer a supplier payment before the first gap.</p></div>}
                  <div className="plain-list">{forecast.daily.slice(0, 14).map((day) => <div className="plain-row" key={day.date}><div><div className="item-name">{day.date}</div><div className="item-detail">Income ₹{day.income} · expense ₹{day.expense}</div></div><strong>₹{day.balance.toLocaleString("en-IN")}</strong></div>)}</div>
                  <p className="notice-text">{forecast.assumptions.join(" ")}</p>
                </>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
