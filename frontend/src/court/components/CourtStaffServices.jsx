import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { apiErrorMessage, readApiResponse } from '../../apiErrors'

const API = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')
const MAX_DATASET_BYTES = 20 * 1024 * 1024
const CATEGORIES = [
  'Login/Access',
  'Case Management',
  'Document Upload',
  'Dataset Management',
  'Technical Issue',
  'Other',
]

async function fetchTickets(token, t) {
  const response = await fetch(`${API}/helpdesk/tickets`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  const result = await response.json()
  if (!response.ok) throw new Error(result.detail || t('court.ticketsLoadFailed'))
  return result
}

async function fetchDocuments(token, id, t) {
  if (!id) return []
  const response = await fetch(`${API}/court/documents?case_id=${encodeURIComponent(id)}`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  const result = await response.json()
  if (!response.ok) throw new Error(result.detail || t('court.documentsLoadFailed'))
  return result
}

async function fetchMyDatasets(token, t) {
  const response = await fetch(`${API}/admin/datasets/mine`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  const result = await readApiResponse(response)
  if (!response.ok) {
    throw new Error(result && result.detail ? result.detail : t('court.datasetsLoadFailed'))
  }
  return result
}

export default function CourtStaffServices({ token, cases, onDatasetUploaded }) {
  const { t } = useTranslation()
  const [tickets, setTickets] = useState([])
  const [ticket, setTicket] = useState({
    subject: '',
    description: '',
    category: CATEGORIES[0],
    priority: 'Medium',
  })
  const [caseId, setCaseId] = useState('')
  const [selectedDocument, setSelectedDocument] = useState(null)
  const [documentType, setDocumentType] = useState('court_order')
  const [documents, setDocuments] = useState([])
  const [datasetFile, setDatasetFile] = useState(null)
  const [datasetResult, setDatasetResult] = useState(null)
  const [datasets, setDatasets] = useState([])
  const [datasetUploading, setDatasetUploading] = useState(false)
  const [datasetsLoading, setDatasetsLoading] = useState(true)
  const [ticketDetails, setTicketDetails] = useState(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const selectedCaseId = caseId || (cases.length ? String(cases[0].id) : '')

  useEffect(() => {
    let active = true
    fetchTickets(token, t)
      .then(result => {
        if (active) {
          setTickets(result)
          setError('')
        }
      })
      .catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [token, t])

  useEffect(() => {
    let active = true
    fetchDocuments(token, selectedCaseId, t)
      .then(result => { if (active) setDocuments(result) })
      .catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [selectedCaseId, token, t])

  useEffect(() => {
    let active = true
    fetchMyDatasets(token, t)
      .then(result => { if (active) setDatasets(result) })
      .catch(err => { if (active) setError(apiErrorMessage(err, t('court.datasetsLoadFailed'))) })
      .finally(() => { if (active) setDatasetsLoading(false) })
    return () => { active = false }
  }, [token, t])

  async function createTicket(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setMessage('')
    try {
      const response = await fetch(`${API}/helpdesk/tickets`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(ticket),
      })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || t('court.ticketCreateFailed'))
      setMessage(t('court.ticketCreated', { key: result.ticket_key }))
      setTicket({ ...ticket, subject: '', description: '' })
      setTickets(await fetchTickets(token, t))
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function uploadDocument(event) {
    event.preventDefault()
    const formElement = event.currentTarget
    if (!selectedDocument || !selectedCaseId) {
      setError(t('court.selectCaseAndPdf'))
      return
    }
    setSaving(true)
    setError('')
    setMessage('')
    try {
      const form = new FormData()
      form.append('file', selectedDocument)
      form.append('document_type', documentType)
      const response = await fetch(`${API}/court/cases/${selectedCaseId}/documents`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || t('court.documentUploadFailed'))
      setMessage(t('court.documentUploaded', { filename: result.filename }))
      setSelectedDocument(null)
      formElement.reset()
      setDocuments(await fetchDocuments(token, selectedCaseId, t))
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function uploadDataset(event) {
    event.preventDefault()
    if (datasetUploading) return
    const formElement = event.currentTarget
    if (!datasetFile) {
      setError(t('court.chooseDataset'))
      return
    }
    if (datasetFile.size > MAX_DATASET_BYTES) {
      setError(t('court.datasetTooLarge'))
      return
    }
    setDatasetUploading(true)
    setError('')
    setMessage('')
    try {
      const form = new FormData()
      form.append('file', datasetFile)
      const response = await fetch(`${API}/admin/datasets/upload`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      })
      const result = await readApiResponse(response)
      if (!response.ok) throw new Error(result?.detail || t('court.datasetUploadFailedWithStatus', { status: response.status }))
      setDatasetResult(result)
      setDatasets(current => [result, ...current.filter(item => item.id !== result.id)])
      onDatasetUploaded?.()
      setDatasetFile(null)
      formElement.reset()
      setMessage(
        result.validation_status === 'valid'
          ? t('court.datasetAwaitingReview', { filename: result.filename })
          : t('court.datasetInvalidAwaitingReview', { filename: result.filename })
      )
      try {
        setDatasets(await fetchMyDatasets(token, t))
      } catch (refreshError) {
        setError(t('court.uploadHistoryRefreshFailed', { error: apiErrorMessage(refreshError, t('court.requestFailed')) }))
      }
    } catch (err) {
      setError(apiErrorMessage(err, t('court.datasetUploadFailed')))
    } finally {
      setDatasetUploading(false)
    }
  }

  async function downloadDocument(item) {
    try {
      const response = await fetch(`${API}/court/documents/${item.id}/download`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (!response.ok) {
        const result = await response.json().catch(() => null)
        throw new Error(result?.detail || t('court.documentDownloadFailed'))
      }
      const url = URL.createObjectURL(await response.blob())
      const link = window.document.createElement('a')
      link.href = url
      link.download = item.filename
      link.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err.message)
    }
  }

  async function showTicket(id) {
    try {
      const response = await fetch(`${API}/helpdesk/tickets/${id}`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || t('court.ticketDetailsUnavailable'))
      setTicketDetails(result)
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section className="court-staff-services" aria-label={t('court.staffServices')}>
      <h3>{t('court.helpdeskDocuments')}</h3>
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
      <div className="court-staff-service-grid">
        <section>
          <h4>{t('court.createTicket')}</h4>
          <form className="court-case-controls" onSubmit={createTicket}>
            <label>{t('court.subject')}
              <input required minLength={3} maxLength={200} value={ticket.subject} onChange={event => setTicket({ ...ticket, subject: event.target.value })} />
            </label>
            <label>{t('court.description')}
              <textarea required minLength={5} maxLength={10000} value={ticket.description} onChange={event => setTicket({ ...ticket, description: event.target.value })} />
            </label>
            <label>{t('court.category')}
              <select value={ticket.category} onChange={event => setTicket({ ...ticket, category: event.target.value })}>
                {CATEGORIES.map((category, index) => <option key={category} value={category}>{t(`court.ticketCategory${index}`)}</option>)}
              </select>
            </label>
            <label>{t('court.priority')}
              <select value={ticket.priority} onChange={event => setTicket({ ...ticket, priority: event.target.value })}>
                {['Low', 'Medium', 'High', 'Critical'].map(priority => <option key={priority} value={priority}>{t(`court.priority${priority}`)}</option>)}
              </select>
            </label>
            <button className="court-analytics-button" disabled={saving}>{t('court.submitTicket')}</button>
          </form>
          <h4>{t('court.myTickets')}</h4>
          {tickets.length ? tickets.map(item => (
            <article className="court-staff-item" key={item.id}>
              <strong>{item.ticket_key} · {item.subject}</strong>
              <span>{item.status.replaceAll('_', ' ')} · {item.priority}</span>
              <button type="button" onClick={() => showTicket(item.id)}>{t('court.viewStatusHistory')}</button>
              {ticketDetails?.id === item.id && (
                <div>
                  {ticketDetails.status_history?.map((entry, index) => (
                    <p key={`${entry.created_at}-${index}`}>{entry.previous_status || t('court.created')} → {entry.new_status} · {new Date(entry.created_at).toLocaleString(document.documentElement.lang || undefined)}</p>
                  ))}
                  {ticketDetails.resolution_notes && <p>{t('court.resolution')}: {ticketDetails.resolution_notes}</p>}
                </div>
              )}
            </article>
          )          ) : <p>{t('court.noTickets')}</p>}
        </section>

        <section>
          <h4>{t('court.uploadCaseDocument')}</h4>
          <form className="court-case-controls" onSubmit={uploadDocument}>
            <label>{t('court.case')}
              <select value={selectedCaseId} onChange={event => setCaseId(event.target.value)} required>
                <option value="">{t('court.selectExistingCase')}</option>
                {cases.map(item => <option key={item.id} value={item.id}>{item.case_number} · {item.title}</option>)}
              </select>
            </label>
            <label>{t('court.documentType')}
              <select value={documentType} onChange={event => setDocumentType(event.target.value)}>
                <option value="court_order">{t('court.docTypeCourtOrder')}</option>
                <option value="pleading">{t('court.docTypePleading')}</option>
                <option value="evidence">{t('court.docTypeEvidence')}</option>
                <option value="affidavit">{t('court.docTypeAffidavit')}</option>
                <option value="other">{t('court.other')}</option>
              </select>
            </label>
            <label>{t('court.pdfFileLimit')}
              <input type="file" accept=".pdf,application/pdf" onChange={event => setSelectedDocument(event.target.files?.[0] || null)} required />
            </label>
            <button className="court-analytics-button" disabled={saving || !cases.length}>{t('court.uploadDocument')}</button>
          </form>
          <h4>{t('court.documentsForCase')}</h4>
          {documents.length ? documents.map(item => (
            <article className="court-staff-item" key={item.id}>
              <strong>{item.filename}</strong>
              <span>{item.document_type.replaceAll('_', ' ')}</span>
              <span>{Math.ceil(item.size_bytes / 1024)} KB · {new Date(item.uploaded_at).toLocaleString(document.documentElement.lang || undefined)}</span>
              <button type="button" onClick={() => downloadDocument(item)}>{t('court.secureDownload')}</button>
            </article>
          )) : <p>{caseId ? t('court.noDocumentsForCase') : t('court.selectCaseForDocuments')}</p>}
        </section>
      </div>
      <section className="court-dataset-upload" id="court-dataset-upload">
        <h4>{t('court.bulkDatasetUpload')}</h4>
        <p>{t('court.datasetUploadLimit')}</p>
        <form className="court-case-controls" onSubmit={uploadDataset}>
          <label>{t('court.datasetFile')}
            <input
              type="file"
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              onChange={event => {
                const selectedFile = event.target.files?.[0] || null
                setDatasetFile(selectedFile)
                setError('')
                if (selectedFile && !/\.(csv|xlsx)$/i.test(selectedFile.name)) {
                  setDatasetFile(null)
                  setError(t('court.csvXlsxOnly'))
                  return
                }
                if (selectedFile && selectedFile.size > MAX_DATASET_BYTES) {
                  setError(t('court.datasetTooLarge'))
                }
              }}
              required
            />
          </label>
          {datasetFile && (
            <p className="dataset-file-info">
            {t('court.selectedFile')}: <strong>{datasetFile.name}</strong> · {(datasetFile.size / (1024 * 1024)).toFixed(2)} MB
            </p>
          )}
          <button className="court-analytics-button" disabled={saving || datasetUploading || !datasetFile || datasetFile.size > MAX_DATASET_BYTES}>
            {datasetUploading ? t('court.uploadingValidating') : t('court.uploadDataset')}
          </button>
        </form>
        {datasetUploading && <p role="status">{t('court.uploadProcessing')}</p>}
        {datasetResult && <DatasetReport dataset={datasetResult} />}
        <h4>{t('court.myRecentDatasets')}</h4>
        {datasetsLoading ? <p>{t('analytics.loadingHistory')}</p> : datasets.length ? (
          <div className="dataset-history-list">
            {datasets.map(dataset => (
              <DatasetReport key={dataset.id} dataset={dataset} compact />
            ))}
          </div>
        ) : <p>{t('court.noUploadedDatasets')}</p>}
      </section>
    </section>
  )
}

function DatasetReport({ dataset, compact = false }) {
  const { t } = useTranslation()
  const report = dataset.validation_report || {}
  return (
    <article className="court-staff-item dataset-result">
      <div className="dataset-result-heading">
        <strong>{dataset.filename}</strong>
        <span className={`status-pill status-${dataset.validation_status}`}>{t(`court.${dataset.validation_status}`)}</span>
        <span className={`status-pill status-${dataset.approval_status}`}>{t(`court.${dataset.approval_status}`)}</span>
      </div>
      <span>{t('analytics.uploaded')}: {dataset.created_at ? new Date(dataset.created_at).toLocaleString(document.documentElement.lang || undefined) : t('court.justNow')}</span>
      {report.file_size_bytes != null && (
        <span>{t('court.fileSize')}: {(report.file_size_bytes / (1024 * 1024)).toFixed(2)} MB</span>
      )}
      <span>
        {report.total_rows ?? report.row_count ?? '—'} {t('analytics.totalRows').toLowerCase()} · {report.valid_rows ?? '—'} {t('analytics.validRows').toLowerCase()} · {report.invalid_rows ?? '—'} {t('analytics.invalidRows').toLowerCase()} {t('court.rows').toLowerCase()}
      </span>
      {!compact && <>
        <span>{t('court.outcome')}: {report.outcome === 'accepted_with_warnings' ? t('court.validatedWithWarnings') : report.outcome === 'awaiting_approval' ? t('court.validAwaitingAdmin') : t('court.invalidForApproval')}</span>
        {report.warnings?.length > 0 && (
          <div><strong>{t('court.warnings')}</strong><ul>{report.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}</ul></div>
        )}
        {report.errors?.length > 0 && (
          <div><strong>{t('court.validationSummary')}</strong><ul>{report.errors.map((error, index) => <li key={`${error}-${index}`}>{error}</li>)}</ul></div>
        )}
        {report.row_errors?.length > 0 && (
          <details>
            <summary>{t('court.showRowErrors', { count: report.invalid_rows })}</summary>
            <ul>{report.row_errors.map(item => (
              <li key={item.row}>{t('court.row')} {item.row}: {item.errors.join(' ')}</li>
            ))}</ul>
          </details>
        )}
      </>}
    </article>
  )
}
