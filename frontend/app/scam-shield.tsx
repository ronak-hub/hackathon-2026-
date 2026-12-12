"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiEnabled, apiRequest } from "../lib/api";

type ScamLesson = {
  slug: string;
  title: string;
  story: string;
  red_flags: string[];
  actions: string[];
  question: string;
  options: string[];
  answer?: number;
  explanation?: string;
};

type ScamAlert = { id: string; title: string; body: string; region: string };
type ScamReport = { id: string; category: string; description: string; created_at: string; status: string };
type ScamProgress = { attempts: number; average_score: number; badge: string | null };

const demoLessons: ScamLesson[] = [
  {
    slug: "upi-collect-request",
    title: "A collect request is not a payment",
    story: "A buyer says they sent money and asks you to approve a UPI collect request to receive it.",
    red_flags: ["Receiving money does not require your UPI PIN.", "Approving a collect request can send money out of your account."],
    actions: ["Decline the request.", "Check your bank app balance directly.", "Call your bank through its official number if money moved."],
    question: "What should you do to receive money?",
    options: ["Enter your UPI PIN", "Decline the request and verify in your bank app", "Share your OTP"],
    answer: 1,
    explanation: "A UPI PIN authorises money leaving your account; it is never needed to receive a payment.",
  },
  {
    slug: "kyc-sim-block",
    title: "Urgent KYC or SIM-block messages",
    story: "A message threatens to block your account unless you open a link and verify personal details.",
    red_flags: ["Urgency and threats are common pressure tactics.", "Unexpected links can steal passwords or OTPs."],
    actions: ["Do not open the link.", "Open the provider's official app yourself.", "Never share an OTP."],
    question: "How should you check an urgent KYC message?",
    options: ["Use the message link", "Open the provider's official app", "Reply with your OTP"],
    answer: 1,
    explanation: "Use a channel you find independently, not links in the suspicious message.",
  },
];

export function ScamShield({ signedIn, role, onSignIn }: { signedIn: boolean; role: string; onSignIn: () => void }) {
  const [lessons, setLessons] = useState<ScamLesson[]>(demoLessons);
  const [alerts, setAlerts] = useState<ScamAlert[]>([]);
  const [reports, setReports] = useState<ScamReport[]>([]);
  const [pendingReports, setPendingReports] = useState<ScamReport[]>([]);
  const [progress, setProgress] = useState<ScamProgress>({ attempts: 0, average_score: 0, badge: null });
  const [selectedLesson, setSelectedLesson] = useState(demoLessons[0].slug);
  const [selectedAnswer, setSelectedAnswer] = useState<number | null>(null);
  const [quizResult, setQuizResult] = useState("");
  const [message, setMessage] = useState("");
  const [checkResult, setCheckResult] = useState("");
  const [jobText, setJobText] = useState("");
  const [jobResult, setJobResult] = useState("");
  const [reportCategory, setReportCategory] = useState("upi");
  const [reportDescription, setReportDescription] = useState("");
  const [identifierType, setIdentifierType] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [identifierResult, setIdentifierResult] = useState("");
  const [alertTitle, setAlertTitle] = useState("");
  const [alertBody, setAlertBody] = useState("");
  const [alertRegion, setAlertRegion] = useState("Pune");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const lesson = lessons.find((item) => item.slug === selectedLesson) ?? lessons[0];

  useEffect(() => {
    if (!apiEnabled()) return;
    let active = true;
    void Promise.all([
      apiRequest<{ items: ScamLesson[] }>("/scam/lessons"),
      apiRequest<{ items: ScamAlert[] }>("/scam/alerts"),
    ]).then(([lessonResult, alertResult]) => {
      if (!active) return;
      setLessons(lessonResult.items);
      setAlerts(alertResult.items);
      setSelectedLesson((current) => lessonResult.items.some((item) => item.slug === current) ? current : lessonResult.items[0]?.slug ?? "");
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "Could not load Scam Shield content.");
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!apiEnabled() || !signedIn) return;
    let active = true;
    void Promise.all([
      apiRequest<{ items: ScamReport[] }>("/scam/reports/mine"),
      apiRequest<ScamProgress>("/scam/progress"),
    ]).then(([reportResult, progressResult]) => {
      if (!active) return;
      setReports(reportResult.items);
      setProgress(progressResult);
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "Could not load your Scam Shield history.");
    });
    return () => { active = false; };
  }, [signedIn]);

  useEffect(() => {
    if (!apiEnabled() || !signedIn || role !== "admin") return;
    let active = true;
    void apiRequest<{ items: ScamReport[] }>("/admin/scam/reports?status=pending").then((result) => {
      if (active) setPendingReports(result.items);
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "Could not load pending scam reports.");
    });
    return () => { active = false; };
  }, [role, signedIn]);

  async function checkMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    try {
      if (apiEnabled()) {
        const result = await apiRequest<{ score: number; level: string; flags: string[]; advice: string }>("/public/scam/check", {
          method: "POST",
          body: JSON.stringify({ text: message }),
        });
        setCheckResult(`${result.level.toUpperCase()} risk (${result.score}/100). ${result.flags.length ? `Warning signs: ${result.flags.join(", ")}. ` : ""}${result.advice}`);
        return;
      }
      const text = message.toLowerCase();
      const flags = ["otp", "urgent", "blocked", "collect", "prize", "fee", "verify", "click", "kyc", "deposit"].filter((word) => text.includes(word));
      const score = Math.min(95, flags.length * 20);
      const level = score >= 55 ? "HIGH" : score >= 25 ? "MEDIUM" : "LOW";
      setCheckResult(`${level} risk (${score}/100). ${flags.length ? `Warning signs: ${flags.join(", ")}. ` : ""}Never share an OTP or UPI PIN; verify with the organisation through its official channel.`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Scam check is unavailable.");
    }
  }

  async function submitQuiz(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!lesson || selectedAnswer === null) return;
    if (apiEnabled() && !signedIn) {
      setNotice("Sign in to save your quiz score.");
      onSignIn();
      return;
    }

    setError("");
    try {
      if (apiEnabled()) {
        const result = await apiRequest<{ score: number; correct: boolean; explanation: string }>(`/scam/lessons/${lesson.slug}/quiz`, {
          method: "POST",
          body: JSON.stringify({ answers: [selectedAnswer] }),
        });
        setQuizResult(`${result.correct ? "Correct" : "Not quite"} · ${result.score}% — ${result.explanation}`);
        const updatedProgress = await apiRequest<ScamProgress>("/scam/progress");
        setProgress(updatedProgress);
      } else {
        const correct = selectedAnswer === lesson.answer;
        setQuizResult(`${correct ? "Correct" : "Not quite"} — ${lesson.explanation}`);
      }

    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not submit the quiz.");
    }

  }

  async function checkJobOffer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    try {
      if (apiEnabled()) {
        const result = await apiRequest<{ score: number; level: string; flags: string[]; advice: string }>("/public/scam/job-check", {
          method: "POST",
          body: JSON.stringify({ text: jobText }),
        });
        setJobResult(`${result.level.toUpperCase()} job risk (${result.score}/100). ${result.flags.length ? `Warning signs: ${result.flags.join(", ")}. ` : ""}${result.advice}`);
      } else {
        const flags = ["fee", "deposit", "whatsapp only", "guaranteed job", "pay to apply", "send otp"].filter((term) => jobText.toLowerCase().includes(term));
        const score = Math.min(95, flags.length * 25);
        setJobResult(`${score >= 55 ? "HIGH" : score >= 25 ? "MEDIUM" : "LOW"} job risk (${score}/100). ${flags.length ? `Warning signs: ${flags.join(", ")}. ` : ""}Never pay a fee or deposit to get a job; verify the employer independently.`);
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Job-offer check is unavailable.");
    }
  }

  async function submitReport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (identifier && !identifierType) {
      setError("Choose whether the identifier is a phone, UPI ID, or website URL.");
      return;
    }
    if (identifierType && !identifier) {
      setError("Enter the identifier or choose None.");
      return;
    }
    if (apiEnabled() && !signedIn) {
      setNotice("Sign in to submit and track a scam report.");
      onSignIn();
      return;
    }
    setError("");
    try {
      if (apiEnabled()) {
        await apiRequest("/scam/reports", {
          method: "POST",
          body: JSON.stringify({
            category: reportCategory,
            description: reportDescription,
            identifier_type: identifier ? identifierType : null,
            identifier: identifier || null,
          }),
        });
        const result = await apiRequest<{ items: ScamReport[] }>("/scam/reports/mine");
        setReports(result.items);
      } else {
        setReports((current) => [{
          id: String(Date.now()),
          category: reportCategory,
          description: reportDescription,
          created_at: new Date().toISOString(),
          status: "pending",
        }, ...current]);
      }
      setReportDescription("");
      setIdentifier("");
      setIdentifierType("");
      setNotice("Report received. If money or account access is at risk, contact your bank and call 1930 in India.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not submit the report.");
    }
  }

  async function publishAlert(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!apiEnabled() || !signedIn || role !== "admin") {
      setError("Sign in with an authorised admin account to publish an alert.");
      return;
    }

    setError("");
    try {
      await apiRequest("/admin/scam/alerts", {
        method: "POST",
        body: JSON.stringify({ title: alertTitle, body: alertBody, region: alertRegion }),
      });
      const result = await apiRequest<{ items: ScamAlert[] }>("/scam/alerts");
      setAlerts(result.items);
      setAlertTitle("");
      setAlertBody("");
      setNotice("Scam alert published.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not publish the alert.");
    }

  }

  async function moderateReport(reportId: string, status: "accepted" | "rejected") {
    setError("");
    try {
      await apiRequest(`/admin/scam/reports/${reportId}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      setPendingReports((current) => current.filter((item) => item.id !== reportId));
      setNotice(`Scam report ${status}.`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not moderate the report.");
    }
  }

  async function checkIdentifier() {
    if (!identifierType || !identifier) {
      setError("Choose an identifier type and enter its value to check community reports.");
      return;
    }
    setError("");
    try {
      if (!apiEnabled()) {
        setIdentifierResult("Community report lookup needs the API connection. Verify through an official channel.");
        return;
      }
      const params = new URLSearchParams({ value: identifier, identifier_type: identifierType });
      const result = await apiRequest<{ report_count: number; score: number; level: string; advice: string }>(`/scam/identifier?${params}`);
      setIdentifierResult(`${result.level.toUpperCase()} community signal · ${result.report_count} reports (${result.score}/100). ${result.advice}`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not check the identifier.");
    }
  }

  return <>
    <div className="heading-row">
      <div>
        <p className="eyebrow">Scam Shield · 95</p>
        <h1 className="page-heading serif">Check before you act.</h1>
        <p className="subheading">Learn warning signs, check a suspicious message, or report a scam safely.</p>
      </div>
    </div>
    {error && <div className="notice-panel" role="alert"><p className="notice-text">{error}</p></div>}
    {notice && <div className="notice-panel" role="status"><p className="notice-text">{notice}</p></div>}
    <div className="content-columns">
      <section>
        <div className="section-head"><h2 className="section-title">Message checker</h2></div>
        <form onSubmit={checkMessage}>
          <div className="field-group">
            <label className="field-label" htmlFor="scam-text">Paste a message or payment request</label>
            <textarea className="field-textarea" id="scam-text" value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Example: Your account will be blocked. Verify your KYC now..." maxLength={5000} required />
          </div>
          <button className="dark-button" type="submit">Check message <span aria-hidden="true">→</span></button>
        </form>
        {checkResult && <div className="notice-panel" style={{ marginTop: 18 }} aria-live="polite"><h3 className="notice-title">Advisory result</h3><p className="notice-text">{checkResult}</p><p className="notice-text">This is a guide, not a guarantee. For financial fraud in India, contact your bank and call 1930.</p></div>}
        <div className="notice-panel" style={{ marginTop: 18 }}><h3 className="notice-title">Safety essentials</h3><p className="notice-text">Never share an OTP or UPI PIN. Receiving money never requires a PIN. Open your bank&apos;s app directly rather than following an unexpected link.</p></div>
      </section>
      <section>
        <div className="section-head"><h2 className="section-title">Job-offer safety check</h2></div>
        <p className="notice-text">Paste the offer or chat. Warning signs include fees, deposits, WhatsApp-only hiring, guaranteed jobs, or urgent OTP requests.</p>
        <form onSubmit={checkJobOffer}>
          <div className="field-group"><label className="field-label" htmlFor="job-offer-text">Job offer text</label><textarea id="job-offer-text" className="field-textarea" value={jobText} onChange={(event) => setJobText(event.target.value)} placeholder="Example: Pay a registration fee and contact us only on WhatsApp..." minLength={3} maxLength={5000} required /></div>
          <button className="dark-button" type="submit">Check job offer</button>
        </form>
        {jobResult && <div className="notice-panel" style={{ marginTop: 18 }} role="status"><h3 className="notice-title">Job-offer advisory</h3><p className="notice-text">{jobResult}</p></div>}
      </section>
      <section>
        <div className="section-head"><h2 className="section-title">Learn the warning signs</h2></div>
        {signedIn && <p className="notice-text" aria-live="polite">{progress.attempts} quiz attempts · average {progress.average_score}%{progress.badge ? ` · ${progress.badge} badge earned` : ""}</p>}
        {lesson && <>
          <div className="field-group">
            <label className="field-label" htmlFor="scam-lesson">Choose a lesson</label>
            <select id="scam-lesson" className="field-select" value={selectedLesson} onChange={(event) => { setSelectedLesson(event.target.value); setSelectedAnswer(null); setQuizResult(""); }}>
              {lessons.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}
            </select>
          </div>
          <div className="notice-panel">
            <h3 className="notice-title">{lesson.title}</h3>
            <p className="notice-text">{lesson.story}</p>
            <strong>Warning signs</strong>
            <ul>{lesson.red_flags.map((flag) => <li key={flag}>{flag}</li>)}</ul>
            <strong>What to do</strong>
            <ul>{lesson.actions.map((action) => <li key={action}>{action}</li>)}</ul>
          </div>
          <form onSubmit={submitQuiz} style={{ marginTop: 16 }}>
            <fieldset className="field-group">
              <legend className="field-label">{lesson.question}</legend>
              {lesson.options.map((option, index) => <label className="inline-row" style={{ justifyContent: "start", margin: "10px 0" }} key={option}><input type="radio" name="scam-quiz" checked={selectedAnswer === index} onChange={() => setSelectedAnswer(index)} />{option}</label>)}
            </fieldset>
            <button className="dark-button" type="submit" disabled={selectedAnswer === null}>Check answer</button>
          </form>
          {quizResult && <p className="notice-text" role="status" style={{ marginTop: 12 }}>{quizResult}</p>}
        </>}
      </section>
    </div>
    <div className="content-columns" style={{ marginTop: 28 }}>
      <section>
        <div className="section-head"><h2 className="section-title">Report a scam</h2></div>
        <form onSubmit={submitReport}>
          <div className="field-group">
            <label className="field-label" htmlFor="scam-report-category">Scam type</label>
            <select id="scam-report-category" className="field-select" value={reportCategory} onChange={(event) => setReportCategory(event.target.value)}>
              <option value="upi">UPI or payment</option><option value="kyc">KYC or account access</option><option value="job">Job offer</option><option value="delivery">Delivery or OTP</option><option value="advance_payment">Advance payment</option><option value="other">Other</option>
            </select>
          </div>
          <div className="field-group"><label className="field-label" htmlFor="scam-report-description">What happened? Do not include passwords, PINs, or OTPs.</label><textarea className="field-textarea" id="scam-report-description" value={reportDescription} onChange={(event) => setReportDescription(event.target.value)} minLength={10} maxLength={2000} required /></div>
          <div className="inline-row">
            <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="scam-identifier-type">Identifier type (optional)</label><select id="scam-identifier-type" className="field-select" value={identifierType} onChange={(event) => setIdentifierType(event.target.value)}><option value="">None</option><option value="phone">Phone</option><option value="upi">UPI ID</option><option value="url">Website URL</option></select></div>
            <div className="field-group" style={{ flex: 1 }}><label className="field-label" htmlFor="scam-identifier">Phone, UPI ID, or URL</label><input id="scam-identifier" className="field-input" value={identifier} onChange={(event) => setIdentifier(event.target.value)} minLength={identifier ? 3 : undefined} maxLength={255} /></div>
          </div>
          <button className="quiet-button" type="button" onClick={checkIdentifier}>Check community reports</button>
          {identifierResult && <p className="notice-text" role="status" style={{ marginTop: 10 }}>{identifierResult}</p>}
          <button className="dark-button" type="submit">Submit report</button>
        </form>
        {signedIn && reports.length > 0 && <div className="plain-list" style={{ marginTop: 18 }}><h3 className="section-title">Your reports</h3>{reports.map((item) => <div className="plain-row" key={item.id}><div><div className="item-name">{item.category.replaceAll("_", " ")}</div><div className="item-detail">{item.description}</div></div><span className="badge">{item.status} · {new Date(item.created_at).toLocaleDateString("en-IN")}</span></div>)}</div>}
      </section>
      <section>
        <div className="section-head"><h2 className="section-title">Local scam alerts</h2></div>
        {alerts.length ? <div className="plain-list">{alerts.map((alert) => <article className="notice-panel" key={alert.id}><span className="eyebrow">{alert.region}</span><h3 className="notice-title">{alert.title}</h3><p className="notice-text">{alert.body}</p></article>)}</div> : <div className="empty-state"><strong>No published local alerts yet.</strong>Keep checking messages carefully and verify payment requests through official channels.</div>}
        <p className="notice-text" style={{ marginTop: 16 }}>For cyber financial fraud in India, call 1930 and report at cybercrime.gov.in.</p>
        {role === "admin" && <form onSubmit={publishAlert} style={{ marginTop: 20 }}>
          <div className="section-head"><h3 className="section-title">Publish an alert</h3></div>
          <div className="field-group"><label className="field-label" htmlFor="alert-title">Title</label><input id="alert-title" className="field-input" value={alertTitle} onChange={(event) => setAlertTitle(event.target.value)} minLength={5} maxLength={160} required /></div>
          <div className="field-group"><label className="field-label" htmlFor="alert-region">Area</label><input id="alert-region" className="field-input" value={alertRegion} onChange={(event) => setAlertRegion(event.target.value)} minLength={2} maxLength={120} required /></div>
          <div className="field-group"><label className="field-label" htmlFor="alert-body">What residents should know</label><textarea id="alert-body" className="field-textarea" value={alertBody} onChange={(event) => setAlertBody(event.target.value)} minLength={10} maxLength={3000} required /></div>
          <button className="dark-button" type="submit">Publish alert</button>
        </form>}
        {role === "admin" && (
          <div style={{ marginTop: 24 }}>
            <div className="section-head"><h3 className="section-title">Moderate scam reports</h3></div>
            {pendingReports.length ? pendingReports.map((report) => (
              <article className="notice-panel" key={report.id}>
                <span className="eyebrow">{report.category.replaceAll("_", " ")}</span>
                <p className="notice-text">{report.description}</p>
                <div className="inline-row">
                  <button className="quiet-button" type="button" onClick={() => void moderateReport(report.id, "accepted")}>Accept report</button>
                  <button className="quiet-button" type="button" onClick={() => void moderateReport(report.id, "rejected")}>Reject report</button>
                </div>
              </article>
            )) : <p className="notice-text">No pending scam reports.</p>}
          </div>
        )}
      </section>
    </div>
  </>;
}
