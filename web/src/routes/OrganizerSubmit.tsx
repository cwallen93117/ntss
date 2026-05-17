import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Header, Nav, Foot } from '../components/Chrome';
import { useGliderClass } from '../lib/glider-class';

type Row = { position: string; first_name: string; last_name: string; score: string; civl_id?: string };

type Method = 'civl' | 'file';

export function OrganizerSubmit() {
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [method, setMethod] = useState<Method | null>(null);

  const [meta, setMeta] = useState({
    title: '',
    first_day: '',
    last_day: '',
    foreign_comp: false,
    sum_task_win: '',
    winner_score: '',
    civl_id: '',
    organizer_name: '',
    organizer_email: '',
    organizer_phone: '',
    notes: '',
  });
  const [civlUrl, setCivlUrl] = useState('');
  const [civlFetching, setCivlFetching] = useState(false);
  const [civlInfo, setCivlInfo] = useState<
    { source_url: string; num_results: number; num_tasks: number } | null
  >(null);
  const [previewRows, setPreviewRows] = useState<Row[]>([]);
  const [csvFile, setCsvFile] = useState<File | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<{ id: number; state: string; num_results: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { hgclass } = useGliderClass();

  const setField = (k: keyof typeof meta, v: any) => setMeta((m) => ({ ...m, [k]: v }));

  const csrf = () => {
    const m = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
    return m ? decodeURIComponent(m[1]) : '';
  };

  const step1Ok = meta.organizer_name.trim().length > 0 && /.+@.+\..+/.test(meta.organizer_email.trim());

  const importDone =
    (method === 'civl' && !!civlInfo) ||
    (method === 'file' && !!csvFile);
  const step2Ok =
    importDone &&
    meta.title.trim().length > 0 &&
    !!meta.first_day &&
    !!meta.last_day;

  const fetchCivl = async () => {
    setError(null);
    setCivlInfo(null);
    if (!civlUrl.trim()) {
      setError('Paste a civlcomps.org results URL first.');
      return;
    }
    setCivlFetching(true);
    try {
      const r = await fetch('/api/uploads/civl-fetch/', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
        body: JSON.stringify({ url: civlUrl.trim() }),
      });
      const body = await r.json();
      if (!r.ok) throw new Error(body.error || body.detail || JSON.stringify(body));
      setMeta((m) => ({
        ...m,
        title: body.title || m.title,
        first_day: body.first_day || m.first_day,
        last_day: body.last_day || m.last_day,
        foreign_comp: body.foreign_comp ?? m.foreign_comp,
        winner_score: body.winner_score ? String(body.winner_score) : m.winner_score,
        sum_task_win: body.sum_task_win ? String(body.sum_task_win) : m.sum_task_win,
        civl_id: body.civl_id || m.civl_id,
      }));
      setPreviewRows(
        (body.results as any[]).map((r) => ({
          position: String(r.position ?? ''),
          first_name: r.first_name ?? '',
          last_name: r.last_name ?? '',
          score: r.score != null ? String(r.score) : '',
          civl_id: r.civl_id != null ? String(r.civl_id) : '',
        }))
      );
      setCsvFile(null);
      setCivlInfo({
        source_url: body.source_url,
        num_results: body.num_results,
        num_tasks: body.num_tasks,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setCivlFetching(false);
    }
  };

  const chooseMethod = (m: Method) => {
    setMethod(m);
    setCivlInfo(null);
    setPreviewRows([]);
    setCsvFile(null);
  };

  const submit = async () => {
    setError(null);
    setResult(null);
    setSubmitting(true);
    try {
      let r: Response;
      if (method === 'file' && csvFile) {
        const fd = new FormData();
        Object.entries(meta).forEach(([k, v]) => fd.append(k, String(v)));
        fd.append('hgclass', String(hgclass));
        fd.append('csv_file', csvFile);
        r = await fetch('/api/uploads/submit/', {
          method: 'POST', body: fd, credentials: 'same-origin',
          headers: { 'X-CSRFToken': csrf() },
        });
      } else {
        const cleanRows = previewRows
          .filter((row) => row.position.trim() && row.last_name.trim())
          .map((row) => ({
            position: Number(row.position),
            first_name: row.first_name.trim(),
            last_name: row.last_name.trim(),
            score: Number(row.score || 0),
            ...(row.civl_id ? { civl_id: Number(row.civl_id) } : {}),
          }));
        if (cleanRows.length === 0) {
          throw new Error('No parsed results to submit — re-run the import.');
        }
        r = await fetch('/api/uploads/submit/', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
          body: JSON.stringify({
            ...meta,
            hgclass,
            sum_task_win: Number(meta.sum_task_win || 0),
            winner_score: Number(meta.winner_score || 0),
            civl_id: meta.civl_id ? Number(meta.civl_id) : null,
            results: cleanRows,
          }),
        });
      }
      const body = await r.json();
      if (!r.ok) throw new Error(body.error || body.detail || JSON.stringify(body));
      setResult(body);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  };

  const stepCls = (n: 1 | 2 | 3) =>
    n < step ? 'wiz-step is-collapsed' : n === step ? 'wiz-step is-open' : 'wiz-step is-pending';
  const stepCheckText = (n: 1 | 2 | 3) =>
    n < step ? '✓ COMPLETE' : n === step ? 'CURRENT STEP' : '';

  return (
    <>
      <Header />
      <Nav active="submit" />

      <main className="shell">
        <div style={{ marginBottom: 14 }}>
          <Link to="/" style={{ fontFamily: 'var(--mono)', fontSize: 11, letterSpacing: '0.06em', color: 'var(--ink-dim)', textDecoration: 'none' }}>
            ← back to standings
          </Link>
        </div>

        <div style={{ marginBottom: 24 }}>
          <h1 style={{
            fontFamily: 'var(--sans)', fontWeight: 800,
            fontSize: 'clamp(34px, 4.6vw, 48px)', lineHeight: 1.05, margin: '0 0 8px',
            letterSpacing: '-0.015em', color: 'var(--ink)',
          }}>
            Submit competition results
          </h1>
          <p style={{ color: 'var(--ink-dim)', margin: 0, maxWidth: 560 }}>
            Three short steps. Comp title and dates get auto-detected from your import — no double entry.
          </p>
        </div>

        {result ? (
          <div className="lift lift--1">
            <p className="eyebrow">▾ Filed</p>
            <h2 className="h-section">Submission received</h2>
            <div style={{
              background: 'rgba(0,84,165,0.06)', border: '1px solid var(--cyan)',
              padding: '20px 26px', maxWidth: 720,
            }}>
              <div style={{ fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--cyan)', letterSpacing: '0.18em' }}>✓ ACCEPTED</div>
              <div style={{ fontFamily: 'var(--sans)', fontWeight: 700, fontSize: 22, marginTop: 6, color: 'var(--ink)' }}>
                Submission #{result.id} · {result.num_results} result rows
              </div>
              <div style={{ fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink-dim)', marginTop: 10, lineHeight: 1.7 }}>
                State: <b style={{ color: 'var(--ink)' }}>{result.state.toUpperCase()}</b><br />
                An NTSS admin will review and approve shortly. Status URL:{' '}
                <code>/api/uploads/submissions/{result.id}/</code>
              </div>
            </div>
            <div style={{ marginTop: 24, display: 'flex', gap: 14 }}>
              <button
                className="btn"
                onClick={() => {
                  setResult(null);
                  setStep(1);
                  setMethod(null);
                  setMeta({
                    title: '', first_day: '', last_day: '', foreign_comp: false,
                    sum_task_win: '', winner_score: '', civl_id: '',
                    organizer_name: '', organizer_email: '', organizer_phone: '', notes: '',
                  });
                  setCivlUrl(''); setCivlInfo(null); setPreviewRows([]); setCsvFile(null);
                }}
              >
                Submit another
              </button>
              <Link to="/" className="btn btn--ghost">Back to rankings</Link>
            </div>
          </div>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: '1.5fr 1fr', gap: 36 }} className="lift lift--2">
            <div className="wiz">
              {/* STEP 1 */}
              <section className={stepCls(1)} data-step="1">
                <div className="wiz-head">
                  <span className="num">1</span>
                  <span className="label">Your contact info</span>
                  <span className="check">{stepCheckText(1)}</span>
                </div>
                {step > 1 && (
                  <div className="wiz-summary">
                    <span>
                      <b style={{ color: 'var(--ink)' }}>{meta.organizer_name || '—'}</b> · {meta.organizer_email || '—'}{meta.organizer_phone ? ` · ${meta.organizer_phone}` : ''}
                    </span>
                    <button type="button" className="edit" onClick={() => setStep(1)}>Edit</button>
                  </div>
                )}
                {step === 1 && (
                  <div className="wiz-body">
                    <p style={{ fontSize: 13, color: 'var(--ink-dim)', margin: '0 0 16px', maxWidth: 560 }}>
                      So the NTSS admin can reach you with questions.
                    </p>
                    <div className="form-grid">
                      <div className="field">
                        <label>Your name</label>
                        <input type="text" placeholder="Jane Doe"
                               value={meta.organizer_name}
                               onChange={(e) => setField('organizer_name', e.target.value)} />
                      </div>
                      <div className="field">
                        <label>Your email</label>
                        <input type="email" placeholder="organizer@example.com"
                               value={meta.organizer_email}
                               onChange={(e) => setField('organizer_email', e.target.value)} />
                      </div>
                      <div className="field span-2">
                        <label>Phone (optional)</label>
                        <input type="tel" placeholder="+1 555 123 4567"
                               value={meta.organizer_phone}
                               onChange={(e) => setField('organizer_phone', e.target.value)} />
                        <span className="hint">For urgent questions only — email is the default.</span>
                      </div>
                    </div>
                    <div className="wiz-foot">
                      <button type="button" className="btn" disabled={!step1Ok}
                              style={{ opacity: step1Ok ? 1 : 0.4, cursor: step1Ok ? 'pointer' : 'not-allowed' }}
                              onClick={() => setStep(2)}>
                        Continue →
                      </button>
                    </div>
                  </div>
                )}
              </section>

              {/* STEP 2 */}
              <section className={stepCls(2)} data-step="2">
                <div className="wiz-head">
                  <span className="num">2</span>
                  <span className="label">About the competition</span>
                  <span className="check">{stepCheckText(2)}</span>
                </div>
                {step > 2 && (
                  <div className="wiz-summary">
                    <span>
                      <b style={{ color: 'var(--ink)' }}>{meta.title || '—'}</b>
                      {meta.first_day && meta.last_day ? ` · ${meta.first_day} → ${meta.last_day}` : ''}
                      {civlInfo ? ` · ${civlInfo.num_results} pilots · imported from CIVL` : ''}
                      {csvFile ? ` · file: ${csvFile.name}` : ''}
                    </span>
                    <button type="button" className="edit" onClick={() => setStep(2)}>Edit</button>
                  </div>
                )}
                {step === 2 && (
                  <div className="wiz-body">
                    <p style={{ fontSize: 13, color: 'var(--ink-dim)', margin: '0 0 18px', maxWidth: 560 }}>
                      Pick how you want to bring in scores. Title, dates and pilots will be auto-detected
                      from CIVL imports. File uploads only carry results — you'll fill in the rest below.
                    </p>

                    <div className="picker">
                      <button type="button"
                              className={`pick-card ${method === 'civl' ? 'is-active' : ''}`}
                              onClick={() => chooseMethod('civl')}>
                        <div className="pick-mark"></div>
                        <div className="icon-glyph">⚡</div>
                        <div className="card-title">Pull from civlcomps.org</div>
                        <div className="card-desc">Paste your CIVL "Overall Results" URL — we fetch and parse it. Title, dates, CIVL id all come along.</div>
                        <div className="card-meta">~ 30 seconds · fewest fields to fill</div>
                      </button>
                      <button type="button"
                              className={`pick-card ${method === 'file' ? 'is-active' : ''}`}
                              onClick={() => chooseMethod('file')}>
                        <div className="pick-mark"></div>
                        <div className="icon-glyph">▾</div>
                        <div className="card-title">Upload a scoring file</div>
                        <div className="card-desc">Drop a CSV from your scoring software. We'll parse pilots on submit; you supply title + dates.</div>
                        <div className="card-meta">CSV (more formats coming)</div>
                      </button>
                    </div>

                    {method === 'civl' && (
                      <section>
                        <div style={{ display: 'flex', gap: 10, alignItems: 'flex-end' }}>
                          <div className="field" style={{ flex: 1 }}>
                            <label>CIVL results URL</label>
                            <input type="url"
                                   placeholder="https://civlcomps.org/event/<slug>/results/<hash>"
                                   value={civlUrl}
                                   onChange={(e) => setCivlUrl(e.target.value)} />
                          </div>
                          <button type="button" className="btn" onClick={fetchCivl} disabled={civlFetching}>
                            {civlFetching ? 'Fetching…' : 'Fetch & parse ↗'}
                          </button>
                        </div>

                        {civlInfo && (
                          <>
                            <div className="import-banner">
                              <div className="check-mark">✓</div>
                              <div className="text">
                                <b>{meta.title}</b>
                                {meta.first_day && meta.last_day ? ` · ${meta.first_day} → ${meta.last_day}` : ''}
                                {' · '}{civlInfo.num_results} pilots · {civlInfo.num_tasks} tasks
                                <span className="sub">
                                  imported from civlcomps.org ·{' '}
                                  <a href={civlInfo.source_url} target="_blank" rel="noreferrer">view source ↗</a>
                                </span>
                              </div>
                            </div>

                            <details className="detected">
                              <summary>Auto-detected details · click to verify / edit</summary>
                              <div className="detected-body">
                                <div className="form-grid">
                                  <div className="field auto span-2">
                                    <label>Competition title <span className="source">↳ FROM CIVL</span></label>
                                    <input type="text" value={meta.title}
                                           onChange={(e) => setField('title', e.target.value)} />
                                  </div>
                                  <div className="field auto">
                                    <label>First day <span className="source">↳ FROM CIVL</span></label>
                                    <input type="date" value={meta.first_day}
                                           onChange={(e) => setField('first_day', e.target.value)} />
                                  </div>
                                  <div className="field auto">
                                    <label>Last day <span className="source">↳ FROM CIVL</span></label>
                                    <input type="date" value={meta.last_day}
                                           onChange={(e) => setField('last_day', e.target.value)} />
                                  </div>
                                  <div className="field auto">
                                    <label>CIVL competition ID <span className="source">↳ FROM CIVL</span></label>
                                    <input type="text" value={meta.civl_id}
                                           onChange={(e) => setField('civl_id', e.target.value)} />
                                  </div>
                                  <div className="field auto">
                                    <label>Σ Task winners <span className="source">↳ FROM CIVL</span></label>
                                    <input type="text" value={meta.sum_task_win}
                                           onChange={(e) => setField('sum_task_win', e.target.value)} />
                                  </div>
                                  <div className="field auto">
                                    <label>Winner score <span className="source">↳ FROM CIVL</span></label>
                                    <input type="text" value={meta.winner_score}
                                           onChange={(e) => setField('winner_score', e.target.value)} />
                                  </div>
                                  <div className="field span-2 checkbox-row">
                                    <input type="checkbox" id="foreign"
                                           checked={meta.foreign_comp}
                                           onChange={(e) => setField('foreign_comp', e.target.checked)} />
                                    <label htmlFor="foreign" style={{ textTransform: 'none', fontSize: 13, letterSpacing: 0, color: 'var(--ink-dim)', margin: 0 }}>
                                      Foreign competition (outside USA / Canada / Mexico)
                                    </label>
                                  </div>
                                </div>
                              </div>
                            </details>
                          </>
                        )}
                      </section>
                    )}

                    {method === 'file' && (
                      <section>
                        <label className="dropzone" style={{ display: 'block' }}>
                          <span className="big">{csvFile ? csvFile.name : 'Drop scoring file here'}</span>
                          <span>or <u>browse</u> · accepts CSV</span>
                          <input type="file" accept=".csv,text/csv"
                                 style={{ display: 'none' }}
                                 onChange={(e) => setCsvFile(e.target.files?.[0] || null)} />
                        </label>

                        {csvFile && (
                          <>
                            <div className="import-banner" style={{
                              background: 'rgba(220,37,28,0.05)',
                              borderColor: 'var(--magenta)',
                            }}>
                              <div className="check-mark" style={{ background: 'var(--magenta)' }}>!</div>
                              <div className="text">
                                <b>{csvFile.name}</b> ready · we'll parse pilots on submit
                                <span className="sub" style={{ color: 'var(--magenta)' }}>
                                  CSVs don't carry the competition title or dates — fill them in below.
                                </span>
                              </div>
                            </div>

                            <div style={{ marginTop: 14 }}>
                              <div className="form-grid">
                                <div className="field needs span-2">
                                  <label>Competition title</label>
                                  <input type="text" placeholder="e.g. Sandpoint Open 2026"
                                         value={meta.title}
                                         onChange={(e) => setField('title', e.target.value)} />
                                  <span className="hint">Include the year if not in the title already.</span>
                                </div>
                                <div className="field needs">
                                  <label>First day</label>
                                  <input type="date" value={meta.first_day}
                                         onChange={(e) => setField('first_day', e.target.value)} />
                                </div>
                                <div className="field needs">
                                  <label>Last day</label>
                                  <input type="date" value={meta.last_day}
                                         onChange={(e) => setField('last_day', e.target.value)} />
                                </div>
                                <div className="field">
                                  <label>CIVL competition ID (optional)</label>
                                  <input type="text" placeholder="if you know it"
                                         value={meta.civl_id}
                                         onChange={(e) => setField('civl_id', e.target.value)} />
                                </div>
                                <div className="field">
                                  <label>Winner score (optional)</label>
                                  <input type="text" placeholder="auto-calc from top row if blank"
                                         value={meta.winner_score}
                                         onChange={(e) => setField('winner_score', e.target.value)} />
                                </div>
                                <div className="field span-2 checkbox-row">
                                  <input type="checkbox" id="foreign-csv"
                                         checked={meta.foreign_comp}
                                         onChange={(e) => setField('foreign_comp', e.target.checked)} />
                                  <label htmlFor="foreign-csv" style={{ textTransform: 'none', fontSize: 13, letterSpacing: 0, color: 'var(--ink-dim)', margin: 0 }}>
                                    Foreign competition (outside USA / Canada / Mexico)
                                  </label>
                                </div>
                              </div>
                              <details style={{ marginTop: 14 }}>
                                <summary style={{ fontFamily: 'var(--mono)', fontSize: 11, letterSpacing: '0.06em', color: 'var(--ink-dim)', cursor: 'pointer' }}>
                                  CSV column format ↓
                                </summary>
                                <pre style={{
                                  fontFamily: 'var(--mono)', fontSize: 11,
                                  background: 'var(--paper-dim)',
                                  border: '1px dashed var(--ink-dim)',
                                  padding: 12, margin: '8px 0 0', lineHeight: 1.6, overflowX: 'auto',
                                }}>{`position,last_name,first_name,score,civl_id
1,Cohn,Josh,945,4521
2,Greece,Nick,929,7740
…`}</pre>
                              </details>
                            </div>
                          </>
                        )}
                      </section>
                    )}

                    <div className="wiz-foot">
                      <button type="button" className="btn btn--ghost" onClick={() => setStep(1)}>← Back</button>
                      <button type="button" className="btn" disabled={!step2Ok}
                              style={{ opacity: step2Ok ? 1 : 0.4, cursor: step2Ok ? 'pointer' : 'not-allowed' }}
                              onClick={() => setStep(3)}>
                        Continue →
                      </button>
                    </div>
                    {error && step === 2 && (
                      <p style={{ color: 'var(--magenta)', marginTop: 12, fontFamily: 'var(--mono)', fontSize: 12 }}>{error}</p>
                    )}
                  </div>
                )}
              </section>

              {/* STEP 3 */}
              <section className={stepCls(3)} data-step="3">
                <div className="wiz-head">
                  <span className="num">3</span>
                  <span className="label">Review &amp; submit</span>
                  <span className="check">{stepCheckText(3)}</span>
                </div>
                {step === 3 && (
                  <div className="wiz-body">
                    <p style={{ fontSize: 13, color: 'var(--ink-dim)', margin: '0 0 14px' }}>
                      Final check before this lands in the admin queue.
                    </p>

                    <p className="eyebrow" style={{ marginTop: 10 }}>▾ Parsed results · preview</p>
                    {method === 'civl' && previewRows.length > 0 ? (
                      <table className="preview-tbl">
                        <thead>
                          <tr><th>Pos</th><th>Pilot</th><th style={{ textAlign: 'right' }}>Score</th></tr>
                        </thead>
                        <tbody>
                          {previewRows.slice(0, 5).map((r, i) => (
                            <tr key={i}>
                              <td className="pos">{r.position}</td>
                              <td>{r.first_name} {r.last_name}</td>
                              <td className="score">{r.score}</td>
                            </tr>
                          ))}
                          {previewRows.length > 5 && (
                            <tr className="more">
                              <td colSpan={3}>… and {previewRows.length - 5} more pilots</td>
                            </tr>
                          )}
                        </tbody>
                      </table>
                    ) : method === 'file' && csvFile ? (
                      <div style={{
                        padding: '14px 18px',
                        background: 'var(--paper-dim)',
                        border: '1px solid var(--paper-edge)',
                        fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink-dim)',
                      }}>
                        File <b style={{ color: 'var(--ink)' }}>{csvFile.name}</b> will be parsed by the
                        server on submit. The admin reviews the parsed rows in the queue before approving.
                      </div>
                    ) : null}

                    <div className="field" style={{ marginTop: 22 }}>
                      <label>Notes for the admin (optional)</label>
                      <textarea rows={3}
                                placeholder="Anything the admin should know — protests, scoring decisions, missing pilots…"
                                value={meta.notes}
                                onChange={(e) => setField('notes', e.target.value)} />
                    </div>

                    <div className="wiz-foot">
                      <button type="button" className="btn btn--ghost" onClick={() => setStep(2)}>← Back</button>
                      <button type="button" className="btn btn--magenta" onClick={submit} disabled={submitting}>
                        {submitting ? 'Submitting…' : 'Submit for review ↗'}
                      </button>
                    </div>
                    {error && (
                      <p style={{ color: 'var(--magenta)', marginTop: 12, fontFamily: 'var(--mono)', fontSize: 12 }}>{error}</p>
                    )}
                  </div>
                )}
              </section>
            </div>

            <aside style={{ position: 'sticky', top: 60, alignSelf: 'start' }}>
              <div className="aside-card">
                <p className="eyebrow" style={{ margin: '0 0 6px' }}>⊕ What happens next</p>
                <ol style={{ fontFamily: 'var(--sans)', fontSize: 13, color: 'var(--ink)', paddingLeft: 18, margin: '6px 0 0', lineHeight: 1.55 }}>
                  <li style={{ marginBottom: 8 }}><b>Your submission lands</b> in an admin queue, marked <i>pending review</i>.</li>
                  <li style={{ marginBottom: 8 }}><b>An NTSS admin verifies</b> the file is parseable and the pilots match.</li>
                  <li style={{ marginBottom: 8 }}><b>One click approves</b>; the recalc runs automatically.</li>
                  <li><b>Your comp appears</b> in the rankings on the next ranking date.</li>
                </ol>
              </div>
            </aside>
          </div>
        )}
      </main>

      <Foot
        note={'Submissions are auto-rejected if required columns are missing or pilot CIVL IDs collide.'}
        right={'Form 7233-1 · rev. 2026-05'}
      />
    </>
  );
}
