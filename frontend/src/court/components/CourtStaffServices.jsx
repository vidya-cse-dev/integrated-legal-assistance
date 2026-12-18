import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { apiErrorMessage, readApiResponse } from '../../apiErrors'

const API = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')
const MAX_DATASET_BYTES = 1024 * 1024 * 1024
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

export default function CourtStaffServices({
  token,
  cases,
  onDatasetUploaded,
  onOpenAdminDatasetApprovals,
}) {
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
  const [datasetReviewPending, setDatasetReviewPending] = useState(false)
  const [datasetPreview, setDatasetPreview] = useState(null)
  const [datasetType, setDatasetType] = useState('court_cases')
  const [fieldMappings, setFieldMappings] = useState({})
  const datasetInputRef = useRef(null)
  const [datasets, setDatasets] = useState([])
  const [datasetUploading, setDatasetUploading] = useState(false)
  const [datasetError, setDatasetError] = useState('')
  const [deletingDatasetId, setDeletingDatasetId] = useState(null)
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

  async function previewDataset(event) {
    event?.preventDefault()
    if (datasetUploading) return
    if (!datasetFile) {
      setDatasetError(t('court.chooseDataset'))
      return
    }
    if (datasetFile.size > MAX_DATASET_BYTES) {
      setDatasetError(t('court.datasetTooLarge'))
      return
    }
    setDatasetUploading(true)
    setDatasetError('')
    setError('')
    setMessage('')
    try {
      const form = new FormData()
      form.append('file', datasetFile)
      form.append('dataset_type', datasetType)
      if (datasetPreview) form.append('field_mappings', JSON.stringify(fieldMappings))
      const response = await fetch(`${API}/admin/datasets/ingestion/preview`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      })
      const result = await readApiResponse(response)
      if (!response.ok) throw new Error(result?.detail || t('court.datasetUploadFailedWithStatus', { status: response.status }))
      setDatasetPreview(result)
      setFieldMappings(result.field_mappings || {})
    } catch (err) {
      setDatasetError(apiErrorMessage(err, t('court.datasetPreviewFailed')))
    } finally {
      setDatasetUploading(false)
    }
  }

    async function confirmDatasetImport(event) {
      event?.preventDefault()
      if (!datasetFile || !datasetPreview || datasetUploading) return
      const requiredFields = datasetPreview.required_fields || []
      const effectiveMappings = {
        ...(datasetPreview.field_mappings || {}),
        ...fieldMappings,
      }
      if (!requiredFields.every(field => effectiveMappings[field])) {
        setDatasetError(t('court.mapRequiredFields'))
        return
      }
      setDatasetUploading(true)
      setDatasetReviewPending(false)
      setError('')
      setMessage('')
      try {
        const form = new FormData()
        form.append('file', datasetFile)
        form.append('dataset_type', datasetType)
        form.append('field_mappings', JSON.stringify(effectiveMappings))
        const response = await fetch(`${API}/admin/datasets/ingestion/import`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}` },
          body: form,
        })
        const result = await readApiResponse(response)
        if (!response.ok) throw new Error(result?.detail || t('court.datasetUploadFailed'))
        setDatasetResult(result)
        setDatasetReviewPending(true)
        setDatasets(current => [result, ...current.filter(item => item.id !== result.id)])
        onDatasetUploaded?.()
        setDatasetFile(null)
        if (datasetInputRef.current) datasetInputRef.current.value = ''
        setDatasetPreview(null)
        setFieldMappings({})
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

    async function downloadIngestionReport(dataset) {
      try {
        const response = await fetch(`${API}/admin/datasets/${dataset.id}/report`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        if (!response.ok) {
          const result = await readApiResponse(response)
          throw new Error(result?.detail || t('court.datasetReportDownloadFailed'))
        }
        const url = URL.createObjectURL(await response.blob())
        const link = window.document.createElement('a')
        link.href = url
        link.download = `dataset-${dataset.id}-ingestion-report.json`
        link.click()
        URL.revokeObjectURL(url)
      } catch (err) {
        setError(apiErrorMessage(err, t('court.datasetReportDownloadFailed')))
      }
    }

    async function deleteDataset(dataset) {
      if (!window.confirm(t('court.confirmDatasetDeletion', { filename: dataset.filename }))) return
      setDeletingDatasetId(dataset.id)
      setError('')
      setMessage('')
      try {
        const response = await fetch(`${API}/admin/datasets/${encodeURIComponent(dataset.id)}`, {
          method: 'DELETE',
          headers: { Authorization: 'Bearer ' + token },
        })
        if (!response.ok) {
          const result = await readApiResponse(response)
          throw new Error(result?.detail || t('court.datasetDeleteFailed'))
        }
        setDatasets(current => current.filter(item => item.id !== dataset.id))
        setDatasetResult(current => current?.id === dataset.id ? null : current)
        setMessage(t('court.datasetDeleted', { filename: dataset.filename }))
        onDatasetUploaded?.()
      } catch (err) {
        setError(apiErrorMessage(err, t('court.datasetDeleteFailed')))
      } finally {
        setDeletingDatasetId(null)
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
      {datasetReviewPending && onOpenAdminDatasetApprovals && (
        <div className="court-case-actions">
          <p>{t('court.datasetReviewNextStep')}</p>
          <button type="button" className="court-analytics-button" onClick={onOpenAdminDatasetApprovals}>
            {t('court.openAdminDatasetReview')}
          </button>
        </div>
      )}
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
        <p>{t('court.supportedDatasetFormats')}</p>
        <form className="court-case-controls" onSubmit={previewDataset}>
          <label>{t('court.datasetType')}
            <select value={datasetType} onChange={event => {
              setDatasetType(event.target.value)
              setDatasetPreview(null)
              setFieldMappings({})
            }}>
              <option value="court_cases">{t('court.datasetCourtCases')}</option>
              <option value="historical_cases">{t('court.datasetHistoricalCases')}</option>
              <option value="lawyer_profiles">{t('court.datasetLawyerProfiles')}</option>
              <option value="public_user_queries">{t('court.datasetLegalQueries')}</option>
              <option value="legal_documents">{t('court.datasetLegalDocuments')}</option>
            </select>
          </label>
          <label>{t('court.datasetFile')}
            <input
              ref={datasetInputRef}
              type="file"
              accept=".csv,.xls,.xlsx,.json,.xml,.txt,.pdf,text/csv,application/json,application/xml,text/plain,application/pdf"
              onChange={event => {
                const selectedFile = event.target.files?.[0] || null
                setDatasetFile(selectedFile)
                setDatasetReviewPending(false)
                setDatasetPreview(null)
                setFieldMappings({})
                setDatasetError('')
                setError('')
                if (selectedFile && selectedFile.size > MAX_DATASET_BYTES) {
                  setDatasetError(t('court.datasetTooLarge'))
                }
              }}
            />
          </label>
          {datasetFile && (
            <p className="dataset-file-info">
            {t('court.selectedFile')}: <strong>{datasetFile.name}</strong> · {(datasetFile.size / (1024 * 1024)).toFixed(2)} MB
            </p>
          )}
          <button className="court-analytics-button" disabled={saving || datasetUploading}>
            {datasetUploading ? t('court.uploadingValidating') : t('court.previewDataset')}
          </button>
          {datasetError && <p role="alert">{datasetError}</p>}
        </form>
        {datasetUploading && <p role="status">{t('court.uploadProcessing')}</p>}
        {datasetPreview && (
          <div className="court-dataset-preview">
            <h4>{t('court.ingestionPreview')}</h4>
            <p>{t('court.detectedFormat')}: <strong>{datasetPreview.detected_format}</strong> · {datasetPreview.report.total_records} {t('analytics.totalRows').toLowerCase()}</p>
            <p>{t('court.qualityCounts', {
              valid: datasetPreview.report.valid_records,
              invalid: datasetPreview.report.invalid_records,
              duplicates: datasetPreview.report.duplicate_records,
            })}</p>
            {datasetPreview.report.errors?.length > 0 && (
              <ul role="alert">{datasetPreview.report.errors.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul>
            )}
            {datasetPreview.report.warnings?.length > 0 && (
              <ul>{datasetPreview.report.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}</ul>
            )}
            <h5>{t('court.reviewFieldMappings')}</h5>
            <div className="court-case-controls">
              {Object.entries(datasetPreview.mapping_candidates || {})
                .filter(([field, candidates]) => datasetPreview.required_fields.includes(field) || candidates.length > 0 || fieldMappings[field])
                .map(([field]) => (
                  <label key={field}>{field.replaceAll('_', ' ')}{datasetPreview.required_fields.includes(field) ? ' *' : ''}
                    <select
                      value={fieldMappings[field] || ''}
                      onChange={event => setFieldMappings(current => {
                        const next = { ...current }
                        if (event.target.value) next[field] = event.target.value
                        else delete next[field]
                        return next
                      })}
                    >
                      <option value="">{t('court.unmappedField')}</option>
                      {datasetPreview.source_columns.map(column => <option key={`${field}-${column}`} value={column}>{column}</option>)}
                    </select>
                  </label>
                ))}
            </div>
            <div className="court-case-actions">
              <button type="button" className="court-analytics-button" disabled={datasetUploading} onClick={() => previewDataset()}>
                {t('court.validateMapping')}
              </button>
              <button type="button" className="court-analytics-button" disabled={datasetUploading} onClick={event => confirmDatasetImport(event)}>
                {t('court.submitForApproval')}
              </button>
            </div>
            {datasetPreview.preview_rows?.length > 0 && (
              <div className="dataset-table-wrap">
                <table>
                  <thead><tr>{Object.keys(datasetPreview.preview_rows[0]).map(column => <th key={column}>{column}</th>)}</tr></thead>
                  <tbody>{datasetPreview.preview_rows.map((row, index) => (
                    <tr key={index}>{Object.values(row).map((value, cellIndex) => <td key={cellIndex}>{value == null ? '' : String(value).slice(0, 300)}</td>)}</tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </div>
        )}
        {datasetResult && (
          <DatasetReport
            dataset={datasetResult}
            onDownloadReport={downloadIngestionReport}
            onDelete={deleteDataset}
            deleting={deletingDatasetId === datasetResult.id}
          />
        )}
        <h4>{t('court.myRecentDatasets')}</h4>
        {datasetsLoading ? <p>{t('analytics.loadingHistory')}</p> : datasets.length ? (
          <div className="dataset-history-list">
            {datasets.map(dataset => (
              <DatasetReport
                key={dataset.id}
                dataset={dataset}
                compact
                onDownloadReport={downloadIngestionReport}
                onDelete={deleteDataset}
                deleting={deletingDatasetId === dataset.id}
              />
            ))}
          </div>
        ) : <p>{t('court.noUploadedDatasets')}</p>}
      </section>
    </section>
  )
}

function DatasetReport({ dataset, compact = false, onDownloadReport, onDelete, deleting = false }) {
  const { t } = useTranslation()
  const report = dataset.validation_report || {}
  return (
    <article className="court-staff-item dataset-result">
      <div className="dataset-result-heading">
        <strong>{dataset.filename}</strong>
        <span className={`status-pill status-${dataset.validation_status}`}>{t(`court.${dataset.validation_status}`)}</span>
        <span className={`status-pill status-${dataset.approval_status}`}>{t(`court.${dataset.approval_status}`)}</span>
      </div>
      <span>{t('court.datasetId')}: {dataset.dataset_id ?? dataset.id}</span>
      <span>{t('analytics.uploaded')}: {(dataset.uploaded_at || dataset.created_at) ? new Date(dataset.uploaded_at || dataset.created_at).toLocaleString(document.documentElement.lang || undefined) : t('court.justNow')}</span>
      {dataset.uploaded_by && <span>{t('court.datasetUploader')}: {dataset.uploaded_by}</span>}
      <span>{t('court.datasetSourceType')}: {dataset.source_type || report.dataset_type || 'unknown'} · {t('court.datasetProcessingStatus')}: {dataset.processing_status || report.processing_status || 'unknown'}</span>
      {report.file_size_bytes != null && (
        <span>{t('court.fileSize')}: {(report.file_size_bytes / (1024 * 1024)).toFixed(2)} MB</span>
      )}
      {report.detected_format && <span>{t('court.detectedFormat')}: {report.detected_format} · {report.dataset_type}</span>}
      <span>
        {report.total_rows ?? report.row_count ?? '—'} {t('analytics.totalRows').toLowerCase()} · {report.valid_rows ?? '—'} {t('analytics.validRows').toLowerCase()} · {report.invalid_rows ?? '—'} {t('analytics.invalidRows').toLowerCase()} {t('court.rows').toLowerCase()}
      </span>
      {onDownloadReport && <button type="button" onClick={() => onDownloadReport(dataset)}>{t('court.downloadIngestionReport')}</button>}
      {onDelete && (
        <button type="button" onClick={() => onDelete(dataset)} disabled={deleting}>
          {deleting ? t('court.deletingDataset') : t('court.deleteDataset')}
        </button>
      )}
      {!compact && <>
        {report.field_mappings && (
          <div>
            <strong>{t('court.reviewFieldMappings')}</strong>
            <ul>{Object.entries(report.field_mappings).map(([field, source]) => <li key={field}>{field} ← {source}</li>)}</ul>
          </div>
        )}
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
