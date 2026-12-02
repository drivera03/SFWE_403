import { useRef, useState } from 'react';
import Navbar from '../components/Navbar';
import { useAuth } from '../hooks/useAuth';
import { canUploadMachineResults, ingestMachineResults } from '../services/machineResultUploads';
import { apiErrorMessage } from '../services/tests';
import '../styles/machine-result-uploads.css';

const MAX_BYTES = 5 * 1024 * 1024;

export default function MachineResults() {
  const { currentUser } = useAuth();
  const fileInput = useRef(null);
  const [file, setFile] = useState(null);
  const [source, setSource] = useState('hl7_analyzer');
  const [messageId, setMessageId] = useState('');
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [summary, setSummary] = useState(null);

  function selectFile(event) {
    const selected = event.target.files?.[0] || null;
    setSummary(null);
    setError('');
    setFile(null);
    if (selected && (!selected.size || selected.size > MAX_BYTES)) {
      setError(selected.size ? 'Choose a file no larger than 5 MiB.' : 'The selected file is empty.');
      event.target.value = '';
      return;
    }
    setFile(selected);
  }

  async function upload(event) {
    event.preventDefault();
    if (uploading) return;
    setError('');
    setSummary(null);
    if (!file || !source.trim()) {
      setError('Choose a result file and enter the analyzer source.');
      return;
    }
    setUploading(true);
    try {
      const result = await ingestMachineResults(file, source, messageId);
      setSummary({ ...result, filename: file.name });
      setFile(null);
      setMessageId('');
      if (fileInput.current) fileInput.current.value = '';
    } catch (err) {
      const status = err.response?.status;
      setError(status === 401 ? 'Your session has expired. Sign in again before uploading.'
        : status === 403 ? 'Your account does not have permission to upload results.'
        : !err.response ? 'The upload could not be confirmed. Check your connection before retrying; the file may already have been received.'
        : apiErrorMessage(err, 'Unable to upload the file.'));
    } finally {
      setUploading(false);
    }
  }

  return (
    <>
      <Navbar />
      <main className="machine-results">
        <header>
          <p className="machine-results-eyebrow">Laboratory workflow</p>
          <h1>Machine results</h1>
          <p>Upload analyzer output for matching to test orders.</p>
        </header>
        {!canUploadMachineResults(currentUser?.role) ? (
          <p role="alert" className="machine-results-error">Machine result uploads are available to lab technicians and lab managers.</p>
        ) : (
          <>
            <section className="machine-results-card" aria-labelledby="upload-heading">
              <h2 id="upload-heading">Upload result file</h2>
              <p id="file-help">UTF-8 text, up to 5 MiB. Supports BARCODE pipe records, HL7-lite OBR/OBX segments, and barcode/result key-value pairs.</p>
              <form onSubmit={upload} aria-busy={uploading}>
                <fieldset disabled={uploading}>
                  <label htmlFor="machine-result-file">Result file</label>
                  <input ref={fileInput} id="machine-result-file" type="file" accept=".txt,.hl7,text/plain" onChange={selectFile} aria-describedby="file-help" required />
                  {file && <p className="machine-results-selected">{file.name} · {(file.size / 1024).toFixed(1)} KiB</p>}
                  <div className="machine-results-fields">
                    <div>
                      <label htmlFor="machine-source">Analyzer source</label>
                      <input id="machine-source" value={source} onChange={(e) => setSource(e.target.value)} maxLength={200} required />
                    </div>
                    <div>
                      <label htmlFor="machine-message-id">Message ID <span>(optional)</span></label>
                      <input id="machine-message-id" value={messageId} onChange={(e) => setMessageId(e.target.value)} maxLength={200} />
                    </div>
                  </div>
                  <button className="btn btn-red" type="submit" disabled={!file || !source.trim() || uploading}>
                    {uploading ? 'Uploading…' : 'Upload results'}
                  </button>
                </fieldset>
              </form>
              <div aria-live="polite">{uploading && <p>Uploading and validating your file. Please wait.</p>}</div>
              {error && <p role="alert" className="machine-results-error">{error}</p>}
              <p className="machine-results-note">Uploads are saved as pending. Repeated uploads create separate entries.</p>
            </section>
            {summary && (
              <section className="machine-results-card" aria-labelledby="result-heading">
                <div role="status" className="machine-results-success">
                  <h2 id="result-heading">Upload received</h2>
                  <p>{summary.filename} · {summary.record_count} parsed record{summary.record_count === 1 ? '' : 's'} · Upload #{summary.id}</p>
                  <p>Pending matching. Clinical test results have not been updated.</p>
                </div>
                <h3>Parsed results</h3>
                <div className="machine-results-table" tabIndex={0} role="region" aria-label="Parsed results table">
                  <table>
                    <caption>Records from the uploaded file</caption>
                    <thead><tr><th scope="col">Barcode</th><th scope="col">Test</th><th scope="col">Result</th><th scope="col">Units</th><th scope="col">Reference range</th></tr></thead>
                    <tbody>{summary.records.map((record, index) => (
                      <tr key={index}><td>{record.barcode}</td><td>{record.test_name || '—'}</td><td>{record.result_numeric ?? record.result_text ?? '—'}</td><td>{record.units || '—'}</td><td>{record.reference_range_text || '—'}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              </section>
            )}
          </>
        )}
      </main>
    </>
  );
}
