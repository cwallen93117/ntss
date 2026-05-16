import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Header, Nav, Foot } from '../components/Chrome';
import { useGliderClass } from '../lib/glider-class';

type Row = { position: string; first_name: string; last_name: string; score: string; civl_id?: string };

const blankRow = (): Row => ({ position: '', first_name: '', last_name: '', score: '', civl_id: '' });

export function OrganizerSubmit() {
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
    notes: '',
  });
  const [rows, setRows] = useState<Row[]>([blankRow(), blankRow(), blankRow()]);
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<{ id: number; state: string; num_results: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [step] = useState<1 | 2 | 3 | 4 | 5>(1);
  const [civlUrl, setCivlUrl] = useState('');
  const [civlFetching, setCivlFetching] = useState(false);
  const [civlInfo, setCivlInfo] = useState<{ source_url: string; num_results: number; num_tasks: number } | null>(null);

  const setField = (k: keyof typeof meta, v: any) => setMeta({ ...meta, [k]: v });
  const setRow = (i: number, k: keyof Row, v: string) => {
    const next = [...rows];
    next[i] = { ...next[i], [k]: v };
    setRows(next);
  };
  const addRow = () => setRows([...rows, blankRow()]);
  const removeRow = (i: number) => setRows(rows.filter((_, j) => j !== i));

  const { hgclass } = useGliderClass();

  const csrf = () => {
    const m = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
    return m ? decodeURIComponent(m[1]) : '';
  };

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
      // Auto-populate meta + rows from the parsed response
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
      setRows((body.results as any[]).map((r) => ({
        position: String(r.position ?? ''),
        first_name: r.first_name ?? '',
        last_name: r.last_name ?? '',
        score: r.score != null ? String(r.score) : '',
        civl_id: r.civl_id != null ? String(r.civl_id) : '',
      })));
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

  const submit = async () => {
    setError(null);
    setResult(null);
    setSubmitting(true);
    try {
      let r: Response;
      if (csvFile) {
        const fd = new FormData();
        Object.entries(meta).forEach(([k, v]) => fd.append(k, String(v)));
        fd.append('hgclass', String(hgclass));
        fd.append('csv_file', csvFile);
        r = await fetch('/api/uploads/submit/', {
          method: 'POST', body: fd, credentials: 'same-origin',
          headers: { 'X-CSRFToken': csrf() },
        });
      } else {
        const cleanRows = rows
          .filter((row) => row.position.trim() && row.last_name.trim())
          .map((row) => ({
            position: Number(row.position),
            first_name: row.first_name.trim(),
            last_name: row.last_name.trim(),
            score: Number(row.score || 0),
            ...(row.civl_id ? { civl_id: Number(row.civl_id) } : {}),
          }));
        if (cleanRows.length === 0) {
          throw new Error('Add at least one result row, or upload a CSV.');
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

  return (
    <>
      <Header />
      <Nav active="submit" />

      <main className="shell">
        <div style={{ marginBottom: 18 }}>
          <Link to="/" style={{ fontFamily: 'var(--mono)', fontSize: 11, letterSpacing: '0.06em', color: 'var(--ink-dim)', textDecoration: 'none' }}>
            ← back to standings
          </Link>
        </div>

        <div style={{ marginBottom: 28 }}>
          <p className="eyebrow" style={{ margin: '0 0 4px' }}>↗ Submit competition results</p>
          <h1 style={{
            fontFamily: 'var(--serif)',
            fontVariationSettings: "'opsz' 144, 'wght' 360, 'SOFT' 30",
            fontSize: 'clamp(34px, 4.6vw, 48px)', lineHeight: 1.05, margin: '4px 0 8px',
          }}>
            File a <em style={{ fontStyle: 'italic', fontVariationSettings: "'opsz' 144, 'wght' 320, 'SOFT' 100", color: 'var(--magenta)' }}>flight plan.</em>
          </h1>
          <p style={{ color: 'var(--ink-dim)', margin: 0, maxWidth: 560 }}>
            Upload your competition's final results. Once approved by an NTSS admin, they merge
            into the public ranking — no email back-and-forth.
          </p>
        </div>


        {result ? (
          <div className="lift lift--1">
            <p className="eyebrow">▾ Filed</p>
            <h2 className="h-section">Submission received</h2>
            <div style={{
              background: 'rgba(12,110,138,0.06)', border: '1px solid var(--cyan)',
              padding: '20px 26px', maxWidth: 720,
            }}>
              <div style={{ fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--cyan)', letterSpacing: '0.18em' }}>✓ ACCEPTED</div>
              <div style={{ fontFamily: 'var(--serif)', fontVariationSettings: "'opsz' 60, 'wght' 460", fontSize: 22, marginTop: 6 }}>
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
                onClick={() => { setResult(null); setRows([blankRow(), blankRow(), blankRow()]); setCsvFile(null); }}
              >
                Submit another
              </button>
              <Link to="/" className="btn btn--ghost">Back to rankings</Link>
            </div>
          </div>
        ) : (
          <>
            <div className="flow lift lift--1">
              {[
                { n: 1, label: 'Compose' },
                { n: 2, label: 'Preview' },
                { n: 3, label: 'Submit' },
                { n: 4, label: 'Admin Review' },
                { n: 5, label: 'Live in Rankings' },
              ].map((s) => (
                <div key={s.n} className={`step ${s.n < step ? 'done' : s.n === step ? 'now' : ''}`}>
                  <span className="num">{s.n}</span> {s.label}
                </div>
              ))}
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1.5fr 1fr', gap: 36 }} className="lift lift--2">
              <div>
                {/* CIVL URL quickstart — populates the form below */}
                <p className="eyebrow">⚡ Quick start</p>
                <h2 className="h-section">Pull from civlcomps.org</h2>
                <p style={{ fontSize: 13, color: 'var(--ink-dim)', margin: '0 0 14px', maxWidth: 560 }}>
                  Paste the CIVL "Overall Results" URL for your comp — we'll fetch the page,
                  parse the standings, and populate the form below. You can still edit
                  anything before submitting.
                </p>
                <div style={{ display: 'flex', gap: 10, alignItems: 'flex-end' }}>
                  <div className="field" style={{ flex: 1 }}>
                    <label>CIVL results URL</label>
                    <input
                      type="url"
                      placeholder="https://civlcomps.org/event/<slug>/results/<hash>"
                      value={civlUrl}
                      onChange={(e) => setCivlUrl(e.target.value)}
                    />
                  </div>
                  <button type="button" className="btn" onClick={fetchCivl} disabled={civlFetching}>
                    {civlFetching ? 'Fetching…' : 'Fetch & parse ↗'}
                  </button>
                </div>
                {civlInfo && (
                  <div style={{
                    marginTop: 12, padding: '10px 14px',
                    background: 'rgba(12,110,138,0.08)', border: '1px solid var(--cyan)',
                    fontFamily: 'var(--mono)', fontSize: 12, color: 'var(--ink)',
                  }}>
                    ✓ Parsed {civlInfo.num_results} pilot{civlInfo.num_results === 1 ? '' : 's'} ·
                    {' '}{civlInfo.num_tasks} task{civlInfo.num_tasks === 1 ? '' : 's'} ·
                    {' '}<a href={civlInfo.source_url} target="_blank" rel="noreferrer"
                            style={{ color: 'var(--cyan)' }}>view source</a>.
                    Review the form below and click Submit when ready.
                  </div>
                )}
                <div className="rule-double"></div>

                <p className="eyebrow">▾ Section A</p>
                <h2 className="h-section">Competition metadata</h2>

                <div className="form-grid">
                  <div className="field span-2">
                    <label>Competition title</label>
                    <input type="text" placeholder="e.g. Sandpoint Open 2026"
                           value={meta.title} onChange={(e) => setField('title', e.target.value)} required />
                    <span className="hint">Include the year if not in the title already.</span>
                  </div>
                  <div className="field">
                    <label>First day</label>
                    <input type="date" value={meta.first_day} onChange={(e) => setField('first_day', e.target.value)} required />
                  </div>
                  <div className="field">
                    <label>Last day</label>
                    <input type="date" value={meta.last_day} onChange={(e) => setField('last_day', e.target.value)} required />
                  </div>
                  <div className="field">
                    <label>Glider class</label>
                    <select disabled>
                      <option>Class 3 — Paragliding</option>
                    </select>
                  </div>
                  <div className="field">
                    <label>CIVL competition ID</label>
                    <input type="text" placeholder="optional"
                           value={meta.civl_id} onChange={(e) => setField('civl_id', e.target.value)} />
                  </div>
                  <div className="field">
                    <label>Σ Task winners</label>
                    <input type="text" value={meta.sum_task_win}
                           onChange={(e) => setField('sum_task_win', e.target.value)} />
                    <span className="hint">Sum of each task winner's score across valid tasks.</span>
                  </div>
                  <div className="field">
                    <label>Winner score</label>
                    <input type="text" value={meta.winner_score}
                           onChange={(e) => setField('winner_score', e.target.value)} />
                    <span className="hint">Overall first-place score after FTV.</span>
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

                <div className="rule-double"></div>

                <p className="eyebrow">▾ Section B</p>
                <h2 className="h-section">Final results</h2>

                <p style={{ fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--ink-dim)', letterSpacing: '0.04em', maxWidth: 560, margin: '0 0 14px' }}>
                  Drop a CSV exported from your scoring software, or fill rows in manually below.
                  CSV takes precedence if both are provided.
                </p>

                <label className="dropzone" style={{ display: 'block' }}>
                  <span className="big">{csvFile ? csvFile.name : 'Drop scoring file here'}</span>
                  <span>or <u>browse</u> · accepts FSDB · Airscore · CSV · PDF</span>
                  <input
                    type="file" accept=".csv,text/csv"
                    style={{ display: 'none' }}
                    onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                  />
                </label>

                {!csvFile && (
                  <>
                    <div style={{
                      display: 'flex', alignItems: 'center', gap: 10, margin: '20px 0',
                      color: 'var(--ink-faint)', fontFamily: 'var(--mono)', fontSize: 10, letterSpacing: '0.18em',
                    }}>
                      <div style={{ flex: 1, height: 1, background: 'var(--paper-edge)' }}></div>
                      <span>OR ENTER MANUALLY</span>
                      <div style={{ flex: 1, height: 1, background: 'var(--paper-edge)' }}></div>
                    </div>

                    <div style={{ display: 'grid', gap: 6 }}>
                      <div className="row-grid" style={{ fontFamily: 'var(--mono)', fontSize: 10, color: 'var(--ink-faint)', letterSpacing: '0.14em', textTransform: 'uppercase', paddingRight: 30 }}>
                        <span style={{ textAlign: 'right' }}>Pos</span>
                        <span>First name</span>
                        <span>Last name</span>
                        <span style={{ textAlign: 'right' }}>Score</span>
                        <span style={{ textAlign: 'right' }}>CIVL ID</span>
                        <span></span>
                      </div>
                      {rows.map((row, i) => (
                        <div className="row-grid" key={i}>
                          <input className="pos-num" placeholder="—" value={row.position}
                                 onChange={(e) => setRow(i, 'position', e.target.value)}
                                 style={{ textAlign: 'right' }} />
                          <input placeholder="first" value={row.first_name}
                                 onChange={(e) => setRow(i, 'first_name', e.target.value)} />
                          <input placeholder="last" value={row.last_name}
                                 onChange={(e) => setRow(i, 'last_name', e.target.value)} />
                          <input style={{ textAlign: 'right' }} placeholder="score" value={row.score}
                                 onChange={(e) => setRow(i, 'score', e.target.value)} />
                          <input style={{ textAlign: 'right' }} placeholder="civl" value={row.civl_id || ''}
                                 onChange={(e) => setRow(i, 'civl_id', e.target.value)} />
                          <button className="x" type="button" onClick={() => removeRow(i)} title="remove">×</button>
                        </div>
                      ))}
                    </div>
                    <button type="button" className="btn btn--ghost" style={{ marginTop: 14 }} onClick={addRow}>
                      + Add row
                    </button>
                  </>
                )}

                <div className="rule-double"></div>

                <p className="eyebrow">▾ Section C</p>
                <h2 className="h-section">Submitter contact</h2>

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
                    <label>Notes (optional)</label>
                    <textarea rows={3}
                              placeholder="Anything the admin should know — protests, scoring decisions, missing pilots…"
                              value={meta.notes}
                              onChange={(e) => setField('notes', e.target.value)} />
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 14, marginTop: 32, alignItems: 'center' }}>
                  <button type="button" className="btn btn--magenta" onClick={submit} disabled={submitting}>
                    {submitting ? 'Submitting…' : 'Submit for review ↗'}
                  </button>
                  <span style={{ fontFamily: 'var(--mono)', fontSize: 11, color: 'var(--ink-faint)', marginLeft: 'auto' }}>
                    ↳ Lands in NTSS admin queue
                  </span>
                </div>
                {error && <p style={{ color: 'var(--magenta)', marginTop: 12, fontFamily: 'var(--mono)', fontSize: 12 }}>{error}</p>}
              </div>

              <aside style={{ position: 'sticky', top: 60, alignSelf: 'start' }}>
                <div style={{
                  background: 'var(--paper-bright)', border: '1px solid var(--ink)',
                  padding: '24px 26px', boxShadow: '4px 4px 0 var(--paper-edge)',
                }}>
                  <p className="eyebrow" style={{ margin: '0 0 6px' }}>⊕ What happens next</p>
                  <ol style={{ fontFamily: 'var(--sans)', fontSize: 14, color: 'var(--ink)', paddingLeft: 18, margin: '6px 0 18px', lineHeight: 1.55 }}>
                    <li style={{ marginBottom: 8 }}><b>Your submission lands</b> in an admin queue, marked <i>pending review</i>.</li>
                    <li style={{ marginBottom: 8 }}><b>An NTSS admin verifies</b> the file is parseable and the pilots match.</li>
                    <li style={{ marginBottom: 8 }}><b>One click approves</b>; the recalc runs automatically.</li>
                    <li><b>Your comp appears</b> in the rankings on the next ranking date.</li>
                  </ol>

                  <p className="eyebrow" style={{ marginTop: 24 }}>CSV format</p>
                  <pre style={{
                    fontFamily: 'var(--mono)', fontSize: 11, background: 'var(--paper)',
                    border: '1px dashed var(--ink-dim)', padding: 12, margin: '8px 0 0',
                    lineHeight: 1.6, overflowX: 'auto',
                  }}>{`position,last_name,first_name,score,civl_id
1,Cohn,Josh,945,4521
2,Greece,Nick,929,7740
…`}</pre>
                  <p style={{ fontFamily: 'var(--mono)', fontSize: 10, color: 'var(--ink-faint)', letterSpacing: '0.04em', marginTop: 8 }}>
                    civl_id is optional but speeds up pilot matching.
                  </p>
                </div>
              </aside>
            </div>
          </>
        )}
      </main>

      <Foot
        note={'Submissions are auto-rejected if required columns are missing or pilot CIVL IDs collide.'}
        right={'Form 7233-1 · rev. 2026-05'}
      />
    </>
  );
}
