"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { apiEnabled, apiRequest } from "../lib/api";

type Guide = { id: string; slug: string; title: string; steps: string[]; estimated_time?: string; documents?: string[]; common_mistakes?: string[]; safety_tips?: string[] };
type Glossary = { term: string; definition: string };

const demoGuides: Record<string, Guide[]> = {
  en: [{ id: "demo-upi", slug: "upi-safety", title: "Use UPI safely", steps: ["Never share your OTP or UPI PIN with anyone.", "Check the receiver's name and amount before paying.", "Decline unexpected collect requests; a PIN authorises money leaving your account.", "Use your bank's official app and contact details if a payment looks wrong."] }],
  hi: [{ id: "demo-upi-hi", slug: "upi-safety-hi", title: "UPI bhugtaan suraksha", steps: ["Apna OTP ya UPI PIN kisi ke saath share na karein.", "Bhugtaan se pehle receiver ka naam aur rakam jaanch lein.", "Anjaan collect request ko mana karein; PIN se paise aapke account se jaate hain.", "Koi bhugtaan galat lage to bank ke official app ya number se sampark karein."] }],
};

function readProgress(): Record<string, boolean> {
  if (typeof window === "undefined") return {};
  try {
    const saved = window.localStorage.getItem("kc-banking-guide-progress");
    return saved ? JSON.parse(saved) as Record<string, boolean> : {};
  } catch {
    return {};
  }
}

export function BankingGuide({ signedIn }: { signedIn: boolean }) {
  const [language, setLanguage] = useState("en");
  const [guides, setGuides] = useState<Guide[]>(demoGuides.en);
  const [glossary, setGlossary] = useState<Glossary[]>([]);
  const [selectedSlug, setSelectedSlug] = useState(demoGuides.en[0].slug);
  const [stepIndex, setStepIndex] = useState(0);
  const [progress, setProgress] = useState<Record<string, boolean>>(readProgress);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");

  const visibleGuides = apiEnabled() ? guides : demoGuides[language] ?? demoGuides.en;
  const guide = useMemo(() => visibleGuides.find((item) => item.slug === selectedSlug) ?? visibleGuides[0], [visibleGuides, selectedSlug]);
  const step = guide?.steps[stepIndex] ?? "";
  const completedCount = Object.values(progress).filter(Boolean).length;

  useEffect(() => {
    if (!apiEnabled()) return;
    let active = true;
    void apiRequest<{ items: Guide[] }>(`/banking/guides?lang=${language}`).then((result) => {
      if (!active) return;
      setGuides(result.items);
      setSelectedSlug(result.items[0]?.slug ?? "");
      setStepIndex(0);
      setAnswer("");
    }).catch((requestError: unknown) => {
      if (active) setError(requestError instanceof Error ? requestError.message : "Could not load banking guides.");
    });
    return () => { active = false; };
  }, [language]);

  useEffect(() => {
    if (!apiEnabled()) return;
    let active = true;
    void apiRequest<{ items: Glossary[] }>(`/banking/glossary?lang=${language}`).then((result) => {
      if (active) setGlossary(result.items);
    }).catch(() => undefined);
    return () => { active = false; };
  }, [language]);

  useEffect(() => {
    if (!apiEnabled() || !signedIn) return;
    let active = true;
    void apiRequest<{ items: { slug: string; completed: boolean }[] }>("/banking/progress").then((result) => {
      if (active) setProgress(Object.fromEntries(result.items.map((item) => [item.slug, item.completed])));
    }).catch(() => undefined);
    return () => { active = false; };
  }, [signedIn]);

  useEffect(() => {
    window.localStorage.setItem("kc-banking-guide-progress", JSON.stringify(progress));
  }, [progress]);

  async function markComplete() {
    if (!guide) return;
    setProgress((current) => ({ ...current, [guide.slug]: true }));
    if (apiEnabled() && signedIn) {
      try {
        await apiRequest("/banking/progress", { method: "POST", body: JSON.stringify({ slug: guide.slug, completed: true }) });
      } catch (requestError) {
        setError(requestError instanceof Error ? requestError.message : "Could not save guide progress.");
      }
    }
  }

  function readAloud() {
    if (!("speechSynthesis" in window)) {
      setError("Read-aloud is not supported by this browser.");
      return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(step);
    utterance.lang = language === "hi" ? "hi-IN" : "en-IN";
    window.speechSynthesis.speak(utterance);
  }

  async function answerQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (apiEnabled() && guide) {
      try {
        const result = await apiRequest<{ answer: string; grounded: boolean }>("/banking/ask", {
          method: "POST",
          body: JSON.stringify({ question, slug: guide.slug }),
        });
        setAnswer(result.answer);
        return;
      } catch (requestError) {
        setError(requestError instanceof Error ? requestError.message : "Could not answer from this guide.");
        return;
      }
    }
    const terms = question.toLowerCase().split(/\W+/).filter((term) => term.length > 2);
    const matches = (guide?.steps ?? []).filter((item) => terms.some((term) => item.toLowerCase().includes(term)));
    setAnswer(matches.length
      ? matches.map((item, index) => `${index + 1}. ${item}`).join(" ")
      : "This guide does not answer that question. Contact your bank using the number on its official website or app.");
  }

  return <>
    <div className="heading-row">
      <div>
        <p className="eyebrow">Accessible banking guide · 101</p>
        <h1 className="page-heading serif">Banking, made clearer.</h1>
        <p className="subheading">Short steps for safer digital payments. This guide is educational, not financial advice.</p>
      </div>
      <span className="badge">{completedCount} completed</span>
    </div>
    {error && <div className="notice-panel" role="alert"><p className="notice-text">{error}</p></div>}
    <div className="content-columns">
      <section>
        <div className="inline-row" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
          <div className="field-group">
            <label className="field-label" htmlFor="guide-language">Language</label>
            <select id="guide-language" className="field-select" value={language} onChange={(event) => { setLanguage(event.target.value); setStepIndex(0); }}>
              <option value="en">English</option><option value="hi">हिन्दी</option>
            </select>
          </div>
          <div className="field-group" style={{ flex: 1 }}>
            <label className="field-label" htmlFor="guide-select">Guide</label>
            <select id="guide-select" className="field-select" value={guide?.slug ?? ""} onChange={(event) => { setSelectedSlug(event.target.value); setStepIndex(0); setAnswer(""); }}>
              {visibleGuides.map((item) => <option value={item.slug} key={item.slug}>{item.title}</option>)}
            </select>
          </div>
        </div>
        {guide ? <>
          <div className="notice-panel">
            <p className="eyebrow">{guide.title}</p>
            <h2 className="notice-title">Step {stepIndex + 1} of {guide.steps.length}</h2>
            <p className="notice-text" style={{ fontSize: 18 }}>{step}</p>
            {guide.estimated_time && <p className="notice-text">Estimated time: {guide.estimated_time}</p>}
            {guide.documents && guide.documents.length > 0 && <p className="notice-text">Documents: {guide.documents.join(", ")}</p>}
            {guide.common_mistakes && guide.common_mistakes.length > 0 && <p className="notice-text">Common mistakes: {guide.common_mistakes.join(", ")}</p>}
            {guide.safety_tips && guide.safety_tips.length > 0 && <p className="notice-text">Safety tips: {guide.safety_tips.join(", ")}</p>}
            <div className="inline-row" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
              <div className="inline-row">
                <button className="quiet-button" type="button" disabled={stepIndex === 0} onClick={() => setStepIndex((current) => Math.max(0, current - 1))}>Previous</button>
                <button className="quiet-button" type="button" disabled={stepIndex >= guide.steps.length - 1} onClick={() => setStepIndex((current) => Math.min(guide.steps.length - 1, current + 1))}>Next</button>
              </div>
              <button className="quiet-button" type="button" onClick={readAloud}>Read this step aloud</button>
            </div>
          </div>
          <ol className="plain-list" aria-label="All guide steps">{guide.steps.map((item, index) => <li className="plain-row" key={`${guide.slug}-${index}`}><span className="badge">{index + 1}</span><span>{item}</span></li>)}</ol>
          <button className="dark-button" type="button" onClick={() => void markComplete()} disabled={progress[guide.slug]}>{progress[guide.slug] ? "Guide completed" : "Mark guide complete"}</button>
        </> : <div className="empty-state"><strong>No guides available in this language yet.</strong>Try English or Hindi.</div>}
      </section>
      <aside>
        <div className="section-head"><h2 className="section-title">Ask about this guide</h2></div>
        <p className="notice-text">Answers are found only in the selected guide steps. If your question is not covered, contact your bank directly.</p>
        <form onSubmit={answerQuestion}>
          <div className="field-group"><label className="field-label" htmlFor="guide-question">Your question</label><textarea className="field-textarea" id="guide-question" value={question} onChange={(event) => setQuestion(event.target.value)} minLength={3} maxLength={300} required /></div>
          <button className="dark-button" type="submit">Find an answer</button>
        </form>
        {answer && <div className="notice-panel" style={{ marginTop: 16 }} role="status"><h3 className="notice-title">From this guide</h3><p className="notice-text">{answer}</p></div>}
        {glossary.length > 0 && <div className="notice-panel" style={{ marginTop: 20 }}><h3 className="notice-title">Banking glossary</h3>{glossary.map((item) => <p className="notice-text" key={item.term}><strong>{item.term}:</strong> {item.definition}</p>)}</div>}
        <div className="notice-panel" style={{ marginTop: 20 }}><h3 className="notice-title">Need urgent help?</h3><p className="notice-text">For financial cyber fraud in India, contact your bank immediately and call 1930.</p></div>
      </aside>
    </div>
  </>;
}
