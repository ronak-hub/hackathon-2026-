"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiEnabled, apiRequest } from "../lib/api";

type Job = { id: string; title: string; skills: string[]; wage_min: number; wage_max: number; languages: string[]; hours: string; location: string; openings: number; deadline: string | null };
type Match = { id: string; title: string; skills: string[]; wage_min: number; wage_max: number; score: number; reasons: string[]; missing_skills: string[]; training: { title: string; provider: string; url: string }[] };
type Training = { id: string; title: string; provider: string; skills: string[]; url: string };

function messageFrom(error: unknown) {
  return error instanceof Error ? error.message : "Could not load job information.";
}

export function JobWorkspace({ signedIn, role, onSignIn }: { signedIn: boolean; role: string; onSignIn: () => void }) {
  const [tab, setTab] = useState<"Profile" | "Matches" | "Employer">("Profile");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [matches, setMatches] = useState<Match[]>([]);
  const [training, setTraining] = useState<Training[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    if (!apiEnabled()) return;
    let active = true;
    void apiRequest<{ items: Job[] }>("/jobs")
      .then((result) => {
        if (active) setJobs(result.items);
      })
      .catch((requestError: unknown) => {
        if (active) setError(messageFrom(requestError));
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!apiEnabled() || !signedIn || role !== "job_seeker" || tab !== "Matches") return;
    let active = true;
    void Promise.all([
      apiRequest<{ items: Match[] }>("/jobs/matches"),
      apiRequest<{ items: Training[] }>("/jobs/training"),
    ]).then(([matchResult, trainingResult]) => {
      if (!active) return;
      setMatches(matchResult.items);
      setTraining(trainingResult.items);
    }).catch((requestError: unknown) => {
      if (active) setError(messageFrom(requestError));
    });
    return () => { active = false; };
  }, [role, signedIn, tab]);

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("profile");
    setError("");
    try {
      await apiRequest("/jobs/profile", {
        method: "PUT",
        body: JSON.stringify({
          skills: String(form.get("skills") ?? "").split(",").map((item) => item.trim()).filter(Boolean),
          languages: String(form.get("languages") ?? "").split(",").map((item) => item.trim()).filter(Boolean),
          education: String(form.get("education") ?? ""),
          availability: String(form.get("availability") ?? "full_time"),
          expected_wage: String(form.get("expected_wage") ?? "").trim() ? Number(form.get("expected_wage")) : null,
          radius_km: Number(form.get("radius_km") || 10),
          lat: String(form.get("lat") ?? "").trim() ? Number(form.get("lat")) : null,
          lng: String(form.get("lng") ?? "").trim() ? Number(form.get("lng")) : null,
        }),
      });
      setNotice("Job-seeker profile saved.");
      setTab("Matches");
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function createJob(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!signedIn) return onSignIn();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy("job");
    setError("");
    try {
      await apiRequest("/jobs", {
        method: "POST",
        body: JSON.stringify({
          title: String(form.get("title")),
          skills: String(form.get("skills") ?? "").split(",").map((item) => item.trim()).filter(Boolean),
          wage_min: Number(form.get("wage_min")),
          wage_max: Number(form.get("wage_max")),
          languages: String(form.get("languages") ?? "").split(",").map((item) => item.trim()).filter(Boolean),
          hours: String(form.get("hours") ?? ""),
          location: String(form.get("location") ?? ""),
          openings: Number(form.get("openings") || 1),
          deadline: String(form.get("deadline")) ? new Date(String(form.get("deadline"))).toISOString() : null,
          lat: String(form.get("lat") ?? "").trim() ? Number(form.get("lat")) : null,
          lng: String(form.get("lng") ?? "").trim() ? Number(form.get("lng")) : null,
        }),
      });
      setNotice("Job published.");
      formElement.reset();
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  async function apply(jobId: string) {
    if (!signedIn) return onSignIn();
    setBusy(`apply-${jobId}`);
    setError("");
    try {
      await apiRequest(`/jobs/${jobId}/apply`, { method: "POST" });
      setNotice("Application sent.");
    } catch (requestError) {
      setError(messageFrom(requestError));
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="job-workspace">
      <div className="heading-row"><div><p className="eyebrow">Local jobs & skills · 98</p><h1 className="page-heading serif">Match skills with local work.</h1><p className="subheading">Build a resume-lite profile, see ranked matches, and check safe hiring tips.</p></div></div>
      {error && <div className="notice-panel" role="alert"><p className="notice-text">{error}</p></div>}
      {notice && <div className="notice-panel" role="status"><p className="notice-text">{notice}</p></div>}
      <div className="tab-list" role="tablist" aria-label="Job sections">
        {(["Profile", "Matches", "Employer"] as const).map((item) => <button key={item} role="tab" aria-selected={tab === item} className={tab === item ? "active" : ""} onClick={() => setTab(item)}>{item}</button>)}
      </div>
      {tab === "Profile" && (
        <section>
          {!signedIn && <div className="empty-state"><strong>Sign in to save your job profile.</strong><button className="primary-button" type="button" onClick={onSignIn}>Sign in</button></div>}
          {signedIn && role !== "job_seeker" && <div className="empty-state"><strong>Switch to the job-seeker role to save a profile.</strong></div>}
          {signedIn && role === "job_seeker" && <form onSubmit={saveProfile}><div className="listing-grid"><label className="field-group"><span className="field-label">Skills (comma-separated)</span><input className="field-input" name="skills" required /></label><label className="field-group"><span className="field-label">Languages</span><input className="field-input" name="languages" /></label><label className="field-group"><span className="field-label">Education</span><input className="field-input" name="education" /></label><label className="field-group"><span className="field-label">Availability</span><select className="field-select" name="availability"><option value="full_time">Full time</option><option value="part_time">Part time</option><option value="weekends">Weekends</option></select></label><label className="field-group"><span className="field-label">Expected wage</span><input className="field-input" name="expected_wage" type="number" min="0" /></label><label className="field-group"><span className="field-label">Location radius (km)</span><input className="field-input" name="radius_km" type="number" min="0.1" max="500" defaultValue="10" /></label><label className="field-group"><span className="field-label">Latitude</span><input className="field-input" name="lat" inputMode="decimal" /></label><label className="field-group"><span className="field-label">Longitude</span><input className="field-input" name="lng" inputMode="decimal" /></label></div><button className="primary-button" type="submit" disabled={busy === "profile"}>Save profile</button></form>}
        </section>
      )}
      {tab === "Matches" && (
        <section>
          {!signedIn && <div className="empty-state"><strong>Sign in to see ranked matches.</strong></div>}
          {signedIn && role !== "job_seeker" && <div className="empty-state"><strong>Switch to the job-seeker role to see matches.</strong></div>}
          {signedIn && role === "job_seeker" && <><div className="listing-grid">{matches.map((match) => <article className="listing-card" key={match.id}><div className="listing-body"><div className="inline-row" style={{ justifyContent: "space-between" }}><h2 className="notice-title">{match.title}</h2><span className="badge">{match.score}% match</span></div><p className="notice-text">₹{match.wage_min.toLocaleString("en-IN")}–₹{match.wage_max.toLocaleString("en-IN")} · {match.skills.join(", ")}</p><p className="notice-text">{match.reasons.join(" · ")}</p>{match.missing_skills.length > 0 && <p className="notice-text">Missing skills: {match.missing_skills.join(", ")}</p>}<button className="quiet-button" type="button" disabled={busy === `apply-${match.id}`} onClick={() => void apply(match.id)}>Apply</button></div></article>)}</div>{training.length > 0 && <div style={{ marginTop: 24 }}><h2 className="section-title">Suggested training</h2><div className="plain-list">{training.map((item) => <div className="plain-row" key={item.id}><div><div className="item-name">{item.title}</div><div className="item-detail">{item.provider} · {item.skills.join(", ")}</div></div>{item.url && <a className="text-action" href={item.url} target="_blank" rel="noreferrer">Open</a>}</div>)}</div></div>}</>}
        </section>
      )}
      {tab === "Employer" && (
        <section>
          {!signedIn && <div className="empty-state"><strong>Sign in as an employer to publish a job.</strong></div>}
          {signedIn && role !== "shop_owner" && role !== "vendor" && <div className="empty-state"><strong>Switch to shop-owner or vendor role to publish jobs.</strong></div>}
          {signedIn && (role === "shop_owner" || role === "vendor") && <form onSubmit={createJob}><div className="listing-grid"><label className="field-group"><span className="field-label">Title</span><input className="field-input" name="title" required /></label><label className="field-group"><span className="field-label">Skills</span><input className="field-input" name="skills" required /></label><label className="field-group"><span className="field-label">Minimum wage</span><input className="field-input" name="wage_min" type="number" min="0" required /></label><label className="field-group"><span className="field-label">Maximum wage</span><input className="field-input" name="wage_max" type="number" min="0" required /></label><label className="field-group"><span className="field-label">Languages</span><input className="field-input" name="languages" /></label><label className="field-group"><span className="field-label">Hours</span><input className="field-input" name="hours" /></label><label className="field-group"><span className="field-label">Location</span><input className="field-input" name="location" /></label><label className="field-group"><span className="field-label">Openings</span><input className="field-input" name="openings" type="number" min="1" defaultValue="1" /></label><label className="field-group"><span className="field-label">Deadline</span><input className="field-input" name="deadline" type="datetime-local" /></label></div><button className="primary-button" type="submit" disabled={busy === "job"}>Publish job</button></form>}
          <div className="plain-list" style={{ marginTop: 24 }}>{jobs.map((job) => <div className="plain-row" key={job.id}><div><div className="item-name">{job.title}</div><div className="item-detail">{job.skills.join(", ")} · ₹{job.wage_min}–₹{job.wage_max}</div></div><span className="badge">{job.openings} opening(s)</span></div>)}</div>
        </section>
      )}
    </div>
  );
}
