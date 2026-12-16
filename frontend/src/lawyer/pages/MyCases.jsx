import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getAccessToken } from '../../user/authUtils.js'
import { getAccountScopedStorageKey } from '../../user/legalChatHistory.js'
import useConsultationRequests from '../useConsultationRequests'
import { cleanDisplayText as cleanLawyerDisplayText } from '../../displayText'
import {
  HISTORICAL_CASE_STATUSES,
  readHistoricalCasePreferences,
  writeHistoricalCasePreferences,
} from '../historicalCasePreferences.js'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')
const MAX_CASE_FILE_BYTES = 50 * 1024 * 1024
const CASE_FIELD_LABELS = {
  case_number: 'caseNumber',
  title: 'caseTitle',
  case_type: 'caseType',
  court_name: 'courtName',
  filing_date: 'filingDate',
  decision_date: 'decisionDate',
  status: 'caseStatus',
}
const CASE_WORKFLOW_STAGE_KEYS = {
  pending: 'lawyerPages.caseStagePending',
  in_review: 'lawyerPages.caseStageReview',
  accepted: 'lawyerPages.caseStageAccepted',
  closed: 'lawyerPages.caseStageClosed',
}
const CASE_STATUS_KEYS = {
  pending: 'lawyerPages.pending',
  ongoing: 'lawyerPages.ongoing',
  closed: 'lawyerPages.closed',
  unverified: 'lawyerPages.unverified',
}
const EMPTY_MANUAL_CASE = {
  case_number: '',
  title: '',
  case_type: '',
  court_name: '',
  filing_date: '',
  status: 'pending',
  decision_date: '',
}

async function readJsonResponse(response, fallback) {
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = body?.detail
    if (typeof detail === 'string') throw new Error(detail)
    if (detail?.message) {
      const duplicates = detail.case_numbers?.length
        ? `: ${detail.case_numbers.join(', ')}`
        : ''
      throw new Error(`${detail.message}${duplicates}`)
    }
    if (Array.isArray(detail) && detail[0]?.msg) throw new Error(detail[0].msg)
    throw new Error(fallback)
  }
  return body
}

async function fetchUploadedCases() {
  const token = getAccessToken()
  if (!token) throw new Error('Your session has expired. Please sign in again.')
  const response = await fetch(`${API_BASE}/api/v1/lawyer/cases`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  const body = await readJsonResponse(response, 'Could not load your uploaded cases.')
  return body.cases || []
}

function MyCases() {
  const { t } = useTranslation()
  const { requests, loading, updatingId, error, updateStatus } = useConsultationRequests()
  const [uploadedCases, setUploadedCases] = useState([])
  const [uploadedCasesLoading, setUploadedCasesLoading] = useState(true)
  const [uploadedCasesError, setUploadedCasesError] = useState('')
  const [deletingDatasetId, setDeletingDatasetId] = useState(null)
  const [deletingCaseId, setDeletingCaseId] = useState(null)
  const [caseDeleteMessage, setCaseDeleteMessage] = useState('')
  const [updatingStageCaseId, setUpdatingStageCaseId] = useState(null)
  const [selectedDatasetId, setSelectedDatasetId] = useState('all')
  const [manualCase, setManualCase] = useState(EMPTY_MANUAL_CASE)
  const [manualSaving, setManualSaving] = useState(false)
  const [manualMessage, setManualMessage] = useState('')
  const [manualError, setManualError] = useState('')
  const [caseFile, setCaseFile] = useState(null)
  const [casePreview, setCasePreview] = useState(null)
  const [fieldMappings, setFieldMappings] = useState({})
  const [caseFileBusy, setCaseFileBusy] = useState(false)
  const [caseFileError, setCaseFileError] = useState('')
  const caseFileInputRef = useRef(null)
  const [historicalExamples, setHistoricalExamples] = useState([])
  const [historicalNotice, setHistoricalNotice] = useState('')
  const [historicalCount, setHistoricalCount] = useState(0)
  const [historicalExamplesError, setHistoricalExamplesError] = useState('')
  const historicalPreferencesKey = useMemo(
    () => getAccountScopedStorageKey(
      getAccessToken(),
      'nyayamarga:lawyer-historical-cases:v1'
    ),
    []
  )
  const [initialHistoricalPreferences] = useState(() => {
    try {
      if (!historicalPreferencesKey) {
        throw new Error(t('lawyerPages.historicalPreferencesUnavailable'))
      }
      return {
        preferences: readHistoricalCasePreferences(
          window.localStorage,
          historicalPreferencesKey
        ),
        error: '',
      }
    } catch (failure) {
      return {
        preferences: { hiddenCaseNumbers: [], statusByCaseNumber: {} },
        error: failure.message || t('lawyerPages.historicalPreferencesUnavailable'),
      }
    }
  })
  const [historicalPreferences, setHistoricalPreferences] = useState(
    initialHistoricalPreferences.preferences
  )
  const [historicalPreferencesError, setHistoricalPreferencesError] = useState(
    initialHistoricalPreferences.error
  )
  const historicalPreferencesReady = Boolean(historicalPreferencesKey)
  const visibleHistoricalExamples = historicalExamples.filter(
    caseItem => !historicalPreferences.hiddenCaseNumbers.includes(caseItem.case_number)
  )
  const cases = requests.filter((request) => (
    request.status === 'Accepted' || request.status === 'Completed'
  ))

  function saveHistoricalPreferences(nextPreferences) {
    if (!historicalPreferencesKey) {
      setHistoricalPreferencesError(t('lawyerPages.historicalPreferencesUnavailable'))
      return
    }
    try {
      writeHistoricalCasePreferences(
        window.localStorage,
        historicalPreferencesKey,
        nextPreferences
      )
      setHistoricalPreferences(nextPreferences)
      setHistoricalPreferencesError('')
    } catch (failure) {
      setHistoricalPreferencesError(
        failure.message || t('lawyerPages.historicalPreferencesUnavailable')
      )
    }
  }

  function hideHistoricalExample(caseItem) {
    saveHistoricalPreferences({
      ...historicalPreferences,
      hiddenCaseNumbers: [
        ...new Set([
          ...historicalPreferences.hiddenCaseNumbers,
          caseItem.case_number,
        ]),
      ],
    })
  }

  function updateHistoricalExampleStatus(caseItem, status) {
    saveHistoricalPreferences({
      ...historicalPreferences,
      statusByCaseNumber: {
        ...historicalPreferences.statusByCaseNumber,
        [caseItem.case_number]: status,
      },
    })
  }

  async function refreshUploadedCases() {
    try {
      setUploadedCases(await fetchUploadedCases())
      setUploadedCasesError('')
    } catch (failure) {
      setUploadedCasesError(failure.message || t('lawyerPages.uploadedCasesLoadFailed'))
    } finally {
      setUploadedCasesLoading(false)
    }
  }

  async function deleteDataset(dataset) {
    const confirmed = window.confirm(t('lawyerPages.confirmDeleteDataset', {
      filename: dataset.filename,
      count: dataset.cases.length,
    }))
    if (!confirmed) return

    setDeletingDatasetId(dataset.id)
    setUploadedCasesError('')
    setCaseDeleteMessage('')
    try {
      const token = getAccessToken()
      const response = await fetch(`${API_BASE}/api/v1/lawyer/cases/datasets/${dataset.id}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      })
      await readJsonResponse(response, t('lawyerPages.deleteDatasetFailed'))
      setCaseDeleteMessage(t('lawyerPages.datasetDeleted'))
      setSelectedDatasetId('all')
      await refreshUploadedCases()
    } catch (failure) {
      const message = failure.message || t('lawyerPages.deleteDatasetFailed')
      await refreshUploadedCases()
      setUploadedCasesError(message)
    } finally {
      setDeletingDatasetId(null)
    }
  }

  async function deleteCase(caseItem) {
    const confirmed = window.confirm(t('lawyerPages.confirmDeleteCase', {
      caseNumber: caseItem.case_number,
    }))
    if (!confirmed) return

    setDeletingCaseId(caseItem.case_id)
    setUploadedCasesError('')
    setCaseDeleteMessage('')
    try {
      const token = getAccessToken()
      const response = await fetch(`${API_BASE}/api/v1/lawyer/cases/${caseItem.case_id}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      })
      const result = await readJsonResponse(response, t('lawyerPages.deleteCaseFailed'))
      if (result.dataset_deleted) setSelectedDatasetId('all')
      setCaseDeleteMessage(t(
        result.dataset_deleted ? 'lawyerPages.datasetDeleted' : 'lawyerPages.caseDeleted'
      ))
      await refreshUploadedCases()
    } catch (failure) {
      const message = failure.message || t('lawyerPages.deleteCaseFailed')
      await refreshUploadedCases()
      setUploadedCasesError(message)
    } finally {
      setDeletingCaseId(null)
    }
  }

  async function updateCaseStage(caseItem, workflowStage) {
    setUpdatingStageCaseId(caseItem.case_id)
    setUploadedCasesError('')
    try {
      const token = getAccessToken()
      const response = await fetch(`${API_BASE}/api/v1/lawyer/cases/${caseItem.case_id}/stage`, {
        method: 'PATCH',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ workflow_stage: workflowStage }),
      })
      await readJsonResponse(response, t('lawyerPages.caseStageUpdateFailed'))
      await refreshUploadedCases()
    } catch (failure) {
      setUploadedCasesError(failure.message || t('lawyerPages.caseStageUpdateFailed'))
    } finally {
      setUpdatingStageCaseId(null)
    }
  }

  useEffect(() => {
    let active = true
    fetchUploadedCases()
      .then((items) => {
        if (active) {
          setUploadedCases(items)
          setUploadedCasesError('')
        }
      })
      .catch((failure) => {
        if (active) setUploadedCasesError(failure.message || t('lawyerPages.uploadedCasesLoadFailed'))
      })
      .finally(() => {
        if (active) setUploadedCasesLoading(false)
      })
    return () => {
      active = false
    }
  }, [t])

  useEffect(() => {
    let active = true
    async function loadHistoricalExamples() {
      const token = getAccessToken()
      if (!token) return
      try {
        const response = await fetch(`${API_BASE}/api/v1/lawyer/historical-case-examples`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        const body = await response.json().catch(() => null)
        if (!response.ok) throw new Error(body?.detail || 'Could not load related historical cases.')
        if (active) {
          setHistoricalExamples(body?.cases || [])
          setHistoricalCount(body?.count || 0)
          setHistoricalNotice(body?.notice || '')
          setHistoricalExamplesError('')
        }
      } catch (failure) {
        if (active) setHistoricalExamplesError(failure.message || 'Could not load related historical cases.')
      }
    }

    loadHistoricalExamples()
    return () => {
      active = false
    }
  }, [])

  async function submitManualCase(event) {
    event.preventDefault()
    setManualSaving(true)
    setManualError('')
    setManualMessage('')
    try {
      const token = getAccessToken()
      const response = await fetch(`${API_BASE}/api/v1/lawyer/cases/manual`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          ...manualCase,
          decision_date: manualCase.status === 'closed' ? manualCase.decision_date : null,
        }),
      })
      const result = await readJsonResponse(response, t('lawyerPages.manualCaseFailed'))
      setManualCase(EMPTY_MANUAL_CASE)
      setManualMessage(t('lawyerPages.manualCaseSaved', { count: result.case_count }))
      await refreshUploadedCases()
    } catch (failure) {
      setManualError(failure.message || t('lawyerPages.manualCaseFailed'))
    } finally {
      setManualSaving(false)
    }
  }

  async function previewCaseFile(event) {
    event.preventDefault()
    if (!caseFile) {
      setCaseFileError(t('lawyerPages.chooseCaseFile'))
      return
    }
    if (caseFile.size > MAX_CASE_FILE_BYTES) {
      setCaseFileError(t('lawyerPages.caseFileTooLarge'))
      return
    }

    setCaseFileBusy(true)
    setCaseFileError('')
    try {
      const token = getAccessToken()
      const form = new FormData()
      form.append('file', caseFile)
      if (casePreview) form.append('field_mappings', JSON.stringify(fieldMappings))
      const response = await fetch(`${API_BASE}/api/v1/lawyer/cases/ingestion/preview`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      })
      const result = await readJsonResponse(response, t('lawyerPages.casePreviewFailed'))
      setCasePreview(result)
      setFieldMappings(result.field_mappings || {})
    } catch (failure) {
      setCaseFileError(failure.message || t('lawyerPages.casePreviewFailed'))
    } finally {
      setCaseFileBusy(false)
    }
  }

  async function importCaseFile() {
    if (!caseFile || !casePreview || caseFileBusy) return
    const requiredFields = casePreview.required_fields || []
    if (!requiredFields.every((field) => fieldMappings[field])) {
      setCaseFileError(t('lawyerPages.mapRequiredCaseFields'))
      return
    }

    setCaseFileBusy(true)
    setCaseFileError('')
    try {
      const token = getAccessToken()
      const form = new FormData()
      form.append('file', caseFile)
      form.append('field_mappings', JSON.stringify(fieldMappings))
      const response = await fetch(`${API_BASE}/api/v1/lawyer/cases/ingestion/import`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      })
      await readJsonResponse(response, t('lawyerPages.caseImportFailed'))
      setCaseFile(null)
      setCasePreview(null)
      setFieldMappings({})
      if (caseFileInputRef.current) caseFileInputRef.current.value = ''
      await refreshUploadedCases()
    } catch (failure) {
      setCaseFileError(failure.message || t('lawyerPages.caseImportFailed'))
    } finally {
      setCaseFileBusy(false)
    }
  }

  const uploadedCaseGroupsByDataset = new Map()
  uploadedCases.forEach((caseItem) => {
    if (!uploadedCaseGroupsByDataset.has(caseItem.dataset_id)) {
      uploadedCaseGroupsByDataset.set(caseItem.dataset_id, {
        id: caseItem.dataset_id,
        filename: caseItem.dataset_filename,
        cases: [],
        selfReported: true,
      })
    }
    const group = uploadedCaseGroupsByDataset.get(caseItem.dataset_id)
    group.cases.push(caseItem)
    group.selfReported = group.selfReported && caseItem.self_reported
  })
  const uploadedCaseGroups = Array.from(uploadedCaseGroupsByDataset.values())
  const selectedDataset = uploadedCaseGroups.find(
    (dataset) => String(dataset.id) === selectedDatasetId
  )
  const visibleCaseGroups = selectedDatasetId === 'all'
    ? uploadedCaseGroups
    : selectedDataset
      ? [selectedDataset]
      : uploadedCaseGroups

  const uploadedCasesSection = (
    <section className="lawyer-uploaded-cases">
      <h2>{t('lawyerPages.uploadedCases')}</h2>
      <p>{t('lawyerPages.sharedCaseReviewNotice')}</p>
      {uploadedCasesError && <p className="lawyer-request-error" role="alert">{cleanLawyerDisplayText(uploadedCasesError)}</p>}
      {caseDeleteMessage && <p className="lawyer-case-import-message" role="status">{caseDeleteMessage}</p>}
      {uploadedCasesLoading ? (
        <p className="lawyer-requests-empty" role="status">{t('lawyerPages.loadingUploadedCases')}</p>
      ) : uploadedCases.length === 0 ? (
        <p className="lawyer-requests-empty">{t('lawyerPages.noUploadedCases')}</p>
      ) : (
        <>
          <div className="lawyer-case-dataset-toolbar">
            <label>
              <span>{t('lawyerPages.selectUploadedDataset')}</span>
              <select
                value={selectedDatasetId}
                disabled={deletingDatasetId !== null || deletingCaseId !== null}
                onChange={(event) => setSelectedDatasetId(event.target.value)}
              >
                <option value="all">{t('lawyerPages.allUploadedDatasets')}</option>
                {uploadedCaseGroups.map((dataset) => (
                  <option key={dataset.id} value={String(dataset.id)}>
                    {dataset.filename} ({dataset.cases.length})
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="lawyer-case-delete-dataset"
              aria-label={t('lawyerPages.deleteDataset', {
                filename: selectedDataset?.filename || '',
              })}
              title={t('lawyerPages.deleteSelectedDataset')}
              disabled={
                !selectedDataset
                || !selectedDataset.selfReported
                || deletingDatasetId !== null
                || deletingCaseId !== null
              }
              onClick={() => {
                if (selectedDataset) deleteDataset(selectedDataset)
              }}
            >
              {deletingDatasetId === selectedDataset?.id ? '…' : (
                <svg viewBox="0 0 16 16" aria-hidden="true">
                  <path d="m4 4 8 8M12 4l-8 8" />
                </svg>
              )}
            </button>
          </div>
          <div className="lawyer-case-dataset-list">
            {visibleCaseGroups.map((dataset) => (
              <section className="lawyer-case-dataset" key={dataset.id}>
                <header className="lawyer-case-dataset-heading">
                  <div>
                    <h3>{dataset.filename}</h3>
                    <p>{t('lawyerPages.datasetCaseCount', { count: dataset.cases.length })}</p>
                  </div>
                </header>
                <div className="lawyer-request-grid">
                  {dataset.cases.map((caseItem) => (
                    <article
                      className="lawyer-card lawyer-request-card"
                      key={caseItem.case_id}
                    >
                      <div className="lawyer-request-heading">
                        <div>
                          <h2>{caseItem.title}</h2>
                          <p className="lawyer-request-id">{caseItem.case_number} · {caseItem.case_type}</p>
                        </div>
                        <div className="lawyer-case-card-badges">
                          <span className={`lawyer-request-status status-${caseItem.workflow_stage || 'pending'}`}>
                            {t(CASE_WORKFLOW_STAGE_KEYS[caseItem.workflow_stage] || CASE_WORKFLOW_STAGE_KEYS.pending)}
                          </span>
                          {['approved', 'rejected'].includes(caseItem.approval_status) && (
                            <span
                              className={`lawyer-request-status lawyer-case-review-status status-${caseItem.approval_status}`}
                              title={t('lawyerPages.datasetReviewStatus')}
                            >
                              {caseItem.approval_status === 'approved'
                                ? t('lawyerPages.approved')
                                : t('lawyerPages.status.rejected')}
                            </span>
                          )}
                          {caseItem.self_reported && (
                            <button
                              type="button"
                              className="lawyer-case-row-delete"
                              aria-label={t('lawyerPages.deleteCase', { caseNumber: caseItem.case_number })}
                              title={t('lawyerPages.deleteCase', { caseNumber: caseItem.case_number })}
                              disabled={
                                deletingDatasetId !== null
                                || deletingCaseId !== null
                                || updatingStageCaseId !== null
                              }
                              onClick={() => deleteCase(caseItem)}
                            >
                              {deletingCaseId === caseItem.case_id ? '…' : (
                                <svg viewBox="0 0 16 16" aria-hidden="true">
                                  <path d="m4 4 8 8M12 4l-8 8" />
                                </svg>
                              )}
                            </button>
                          )}
                        </div>
                      </div>
                      <dl className="lawyer-request-details">
                        <div><dt>{t('lawyerPages.courtName')}</dt><dd>{caseItem.court_name}</dd></div>
                        <div><dt>{t('lawyerPages.filingDate')}</dt><dd>{caseItem.filing_date || '—'}</dd></div>
                        <div>
                          <dt>{t('lawyerPages.caseStatus')}</dt>
                          <dd>
                            {CASE_STATUS_KEYS[String(caseItem.status || '').toLowerCase()]
                              ? t(CASE_STATUS_KEYS[String(caseItem.status).toLowerCase()])
                              : caseItem.status || '—'}
                          </dd>
                        </div>
                        {caseItem.decision_date && (
                          <div><dt>{t('lawyerPages.decisionDate')}</dt><dd>{caseItem.decision_date}</dd></div>
                        )}
                        <div>
                          <dt>{t('lawyerPages.caseWorkflowStage')}</dt>
                          <dd>
                            {caseItem.self_reported ? (
                              <select
                                className="lawyer-case-stage-select"
                                aria-label={t('lawyerPages.caseStageFor', { caseNumber: caseItem.case_number })}
                                value={caseItem.workflow_stage || 'pending'}
                                disabled={
                                  updatingStageCaseId !== null
                                  || deletingDatasetId !== null
                                  || deletingCaseId !== null
                                }
                                onChange={(event) => updateCaseStage(caseItem, event.target.value)}
                              >
                                <option value="pending">{t('lawyerPages.caseStagePending')}</option>
                                <option value="in_review">{t('lawyerPages.caseStageReview')}</option>
                                <option value="accepted">{t('lawyerPages.caseStageAccepted')}</option>
                                <option value="closed">{t('lawyerPages.caseStageClosed')}</option>
                              </select>
                            ) : (
                              t(CASE_WORKFLOW_STAGE_KEYS[caseItem.workflow_stage] || CASE_WORKFLOW_STAGE_KEYS.pending)
                            )}
                          </dd>
                        </div>
                      </dl>
                      {caseItem.review_notes && (
                        <p className="lawyer-request-id">{t('lawyerPages.reviewNotes')}: {caseItem.review_notes}</p>
                      )}
                    </article>
                  ))}
                </div>
              </section>
            ))}
          </div>
        </>
      )}
    </section>
  )

  return (
    <div className="lawyer-requests-page">
      <header className="lawyer-requests-header">
        <h1>{t('lawyerPages.myCases')}</h1>
        <p>{t('lawyerPages.trackCases')}</p>
      </header>

      {uploadedCasesSection}
      {error && <p className="lawyer-request-error" role="alert">{error}</p>}
      <section className="lawyer-case-import">
        <h2>{t('lawyerPages.addCaseRecords')}</h2>
        <p>{t('lawyerPages.caseImportPrivacy')}</p>
        <div className="lawyer-case-import-grid">
          <form className="lawyer-case-entry-form" onSubmit={submitManualCase}>
            <h3>{t('lawyerPages.addCaseManually')}</h3>
            <label>
              {t('lawyerPages.caseNumber')}
              <input
                value={manualCase.case_number}
                onChange={(event) => setManualCase({ ...manualCase, case_number: event.target.value })}
                maxLength={100}
                required
              />
            </label>
            <label>
              {t('lawyerPages.caseTitle')}
              <input
                value={manualCase.title}
                onChange={(event) => setManualCase({ ...manualCase, title: event.target.value })}
                maxLength={250}
                required
              />
            </label>
            <label>
              {t('lawyerPages.caseType')}
              <input
                value={manualCase.case_type}
                onChange={(event) => setManualCase({ ...manualCase, case_type: event.target.value })}
                maxLength={100}
                required
              />
            </label>
            <label>
              {t('lawyerPages.courtName')}
              <input
                value={manualCase.court_name}
                onChange={(event) => setManualCase({ ...manualCase, court_name: event.target.value })}
                maxLength={200}
                required
              />
            </label>
            <label>
              {t('lawyerPages.filingDate')}
              <input
                type="date"
                value={manualCase.filing_date}
                onChange={(event) => setManualCase({ ...manualCase, filing_date: event.target.value })}
                required
              />
            </label>
            <label>
              {t('lawyerPages.caseStatus')}
              <select
                value={manualCase.status}
                onChange={(event) => setManualCase({
                  ...manualCase,
                  status: event.target.value,
                  decision_date: event.target.value === 'closed' ? manualCase.decision_date : '',
                })}
              >
                <option value="pending">{t('lawyerPages.pending')}</option>
                <option value="ongoing">{t('lawyerPages.ongoing')}</option>
                <option value="closed">{t('lawyerPages.closed')}</option>
                <option value="unverified">{t('lawyerPages.unverified')}</option>
              </select>
            </label>
            {manualCase.status === 'closed' && (
              <label>
                {t('lawyerPages.decisionDate')}
                <input
                  type="date"
                  value={manualCase.decision_date}
                  onChange={(event) => setManualCase({ ...manualCase, decision_date: event.target.value })}
                  required
                />
              </label>
            )}
            {manualError && <p className="lawyer-request-error" role="alert">{cleanLawyerDisplayText(manualError)}</p>}
            {manualMessage && <p className="lawyer-case-import-message" role="status">{manualMessage}</p>}
            <button type="submit" className="lawyer-case-import-button" disabled={manualSaving}>
              {manualSaving ? t('lawyerPages.savingCase') : t('lawyerPages.saveManualCase')}
            </button>
          </form>

          <div className="lawyer-case-entry-form">
            <h3>{t('lawyerPages.uploadCaseDataset')}</h3>
            <p>{t('lawyerPages.caseFileFormats')}</p>
            <form onSubmit={previewCaseFile}>
              <label>
                {t('lawyerPages.caseFile')}
                <input
                  ref={caseFileInputRef}
                  type="file"
                  accept=".csv,.xls,.xlsx,text/csv,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                  onChange={(event) => {
                    setCaseFile(event.target.files?.[0] || null)
                    setCasePreview(null)
                    setFieldMappings({})
                    setCaseFileError('')
                  }}
                  required
                />
              </label>
              {caseFile && (
                <p className="lawyer-case-file-info">
                  {caseFile.name} · {(caseFile.size / (1024 * 1024)).toFixed(2)} MB
                </p>
              )}
              {caseFileError && <p className="lawyer-request-error" role="alert">{cleanLawyerDisplayText(caseFileError)}</p>}
              <button type="submit" className="lawyer-case-import-button" disabled={caseFileBusy}>
                {caseFileBusy ? t('lawyerPages.validatingCaseFile') : t('lawyerPages.previewCaseFile')}
              </button>
            </form>
            {casePreview && (
              <div className="lawyer-case-import-preview">
                <h4>{t('lawyerPages.caseImportPreview')}</h4>
                <p>{t('lawyerPages.caseImportCounts', {
                  valid: casePreview.report.valid_records,
                  invalid: casePreview.report.invalid_records,
                  duplicates: casePreview.report.duplicate_records,
                })}</p>
                {casePreview.report.errors?.length > 0 && (
                  <ul role="alert">
                    {casePreview.report.errors.map((item) => <li key={item}>{item}</li>)}
                  </ul>
                )}
                {casePreview.report.row_errors?.length > 0 && (
                  <ul role="alert">
                    {casePreview.report.row_errors.map((item) => (
                      <li key={item.row}>
                        {t('lawyerPages.caseImportRowError', { row: item.row })}: {item.errors.join(', ')}
                      </li>
                    ))}
                  </ul>
                )}
                {casePreview.report.warnings?.length > 0 && (
                  <ul>{casePreview.report.warnings.map((item) => <li key={item}>{item}</li>)}</ul>
                )}
                <div className="lawyer-case-mappings">
                  {Object.entries(casePreview.mapping_candidates || {})
                    .filter(([field, candidates]) => (
                      casePreview.required_fields.includes(field)
                      || candidates.length > 0
                      || fieldMappings[field]
                    ))
                    .map(([field]) => (
                      <label key={field}>
                        {t(`lawyerPages.${CASE_FIELD_LABELS[field] || field}`)}
                        {casePreview.required_fields.includes(field) ? ' *' : ''}
                        <select
                          value={fieldMappings[field] || ''}
                          onChange={(event) => setFieldMappings((current) => {
                            const next = { ...current }
                            if (event.target.value) next[field] = event.target.value
                            else delete next[field]
                            return next
                          })}
                        >
                          <option value="">{t('lawyerPages.unmappedCaseField')}</option>
                          {casePreview.source_columns.map((column) => (
                            <option key={`${field}-${column}`} value={column}>{column}</option>
                          ))}
                        </select>
                      </label>
                    ))}
                </div>
                {casePreview.preview_rows?.length > 0 && (
                  <div className="lawyer-case-preview-table">
                    <table>
                      <thead>
                        <tr>
                          {Object.keys(casePreview.preview_rows[0]).map((column) => <th key={column}>{column}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {casePreview.preview_rows.map((row, index) => (
                          <tr key={index}>
                            {Object.values(row).map((value, cellIndex) => (
                              <td key={cellIndex}>{value == null ? '' : String(value).slice(0, 200)}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                <button
                  type="button"
                  className="lawyer-case-import-button"
                  onClick={importCaseFile}
                  disabled={
                    caseFileBusy
                    || casePreview.report.validation_status !== 'valid'
                    || !casePreview.required_fields.every((field) => fieldMappings[field])
                  }
                >
                  {caseFileBusy ? t('lawyerPages.importingCases') : t('lawyerPages.importCases')}
                </button>
              </div>
            )}
          </div>
        </div>
      </section>

      {loading ? (
        <p className="lawyer-requests-empty" role="status">{t('lawyerPages.loadingCases')}</p>
      ) : cases.length === 0 ? (
        <p className="lawyer-requests-empty">{t('lawyerPages.noCasesYet')}</p>
      ) : (
        <div className="lawyer-request-grid">
          {cases.map((caseItem) => (
            <article className="lawyer-card lawyer-request-card" key={caseItem.id}>
            <div className="lawyer-request-heading">
              <div>
                <h2>{caseItem.subject}</h2>
                <p className="lawyer-request-id">{t('lawyerPages.caseId', { id: caseItem.id })}</p>
              </div>
              <span className={`lawyer-request-status status-${caseItem.status.toLowerCase()}`}>
                {caseItem.status === 'Accepted' ? t('lawyerPages.ongoing') : t('lawyerPages.completed')}
              </span>
            </div>

            <dl className="lawyer-request-details">
              <div><dt>{t('lawyerPages.client')}</dt><dd>{caseItem.client_name}</dd></div>
              <div><dt>{t('lawyerPages.preferredDate')}</dt><dd>{new Date(caseItem.requested_date).toLocaleString()}</dd></div>
              <div><dt>{t('lawyerPages.details')}</dt><dd>{caseItem.description}</dd></div>
            </dl>

            {caseItem.status === 'Accepted' && (
              <div className="lawyer-request-actions">
                <button
                  className="lawyer-request-accept"
                  disabled={updatingId === caseItem.id}
                  onClick={() => updateStatus(caseItem.id, 'Completed')}
                >
                  {updatingId === caseItem.id ? t('lawyerPages.updating') : t('lawyerPages.markCompleted')}
                </button>
              </div>
            )}
          </article>
          ))}
        </div>
      )}
      <section className="lawyer-uploaded-cases">
        <h2>{t('lawyerPages.historicalExamples')}</h2>
        {historicalNotice && (
          <p className="lawyer-requests-empty">
            {cleanLawyerDisplayText(historicalNotice)}
            {historicalCount > visibleHistoricalExamples.length
              ? ` ${t('lawyerPages.historicalCount', { shown: visibleHistoricalExamples.length, total: historicalCount })}`
              : ''}
          </p>
        )}
        {historicalExamples.length > 0 && (
          <p className="lawyer-historical-tracking-note">
            {t('lawyerPages.historicalTrackingNote')}
          </p>
        )}
        {historicalExamplesError && (
          <p className="lawyer-request-error" role="alert">{cleanLawyerDisplayText(historicalExamplesError)}</p>
        )}
        {historicalPreferencesError && (
          <p className="lawyer-request-error" role="alert">
            {cleanLawyerDisplayText(historicalPreferencesError)}
          </p>
        )}
        {historicalPreferencesReady && visibleHistoricalExamples.length > 0 && (
          <div className="lawyer-request-grid">
            {visibleHistoricalExamples.map(caseItem => (
              <article
                className="lawyer-card lawyer-request-card"
                key={caseItem.case_number}
              >
                <div className="lawyer-request-heading">
                  <div>
                    <h2>{caseItem.title}</h2>
                    <p className="lawyer-request-id">
                      {caseItem.case_number} · {caseItem.case_type}
                    </p>
                  </div>
                  {caseItem.status && (
                    <span className={`lawyer-request-status status-${caseItem.status.toLowerCase()}`}>
                      {caseItem.status}
                    </span>
                  )}
                  <button
                    type="button"
                    className="lawyer-historical-example-remove"
                    aria-label={t('lawyerPages.removeHistoricalExample', {
                      caseNumber: caseItem.case_number,
                    })}
                    title={t('lawyerPages.removeHistoricalExample', {
                      caseNumber: caseItem.case_number,
                    })}
                    disabled={!historicalPreferencesReady || !historicalPreferencesKey}
                    onClick={() => hideHistoricalExample(caseItem)}
                  >
                    <svg viewBox="0 0 16 16" aria-hidden="true">
                      <path d="M3 4h10M6 4V2.5h4V4m2 0-.6 9H4.6L4 4m2 2v5m4-5v5" />
                    </svg>
                  </button>
                </div>
                <dl className="lawyer-request-details">
                  <div><dt>{t('lawyerPages.filingDate')}</dt><dd>{caseItem.filing_date || '—'}</dd></div>
                  <div>
                    <dt>{t('lawyerPages.court')}</dt>
                    <dd>{[caseItem.court_level, caseItem.court_type].filter(Boolean).join(' · ') || '—'}</dd>
                  </div>
                  <div><dt>{t('lawyerPages.jurisdiction')}</dt><dd>{caseItem.jurisdiction || '—'}</dd></div>
                  <div><dt>{t('lawyerPages.stage')}</dt><dd>{caseItem.stage || '—'}</dd></div>
                  <div><dt>{t('lawyerPages.hearings')}</dt><dd>{caseItem.number_of_hearings || '—'}</dd></div>
                  <div><dt>{t('lawyerPages.resolution')}</dt><dd>{caseItem.resolution_type || '—'}</dd></div>
                  <div>
                    <dt>{t('lawyerPages.historicalTrackingStatus')}</dt>
                    <dd>
                      <select
                        className="lawyer-case-stage-select"
                        aria-label={t('lawyerPages.historicalStatusFor', {
                          caseNumber: caseItem.case_number,
                        })}
                        value={historicalPreferences.statusByCaseNumber[caseItem.case_number] || 'unverified'}
                        disabled={!historicalPreferencesReady || !historicalPreferencesKey}
                        onChange={(event) => updateHistoricalExampleStatus(caseItem, event.target.value)}
                      >
                        {HISTORICAL_CASE_STATUSES.map(status => (
                          <option key={status} value={status}>
                            {t(CASE_STATUS_KEYS[status])}
                          </option>
                        ))}
                      </select>
                    </dd>
                  </div>
                </dl>
              </article>
            ))}
          </div>
        )}
        {historicalPreferencesReady && historicalExamples.length > 0 && visibleHistoricalExamples.length === 0 && (
          <p className="lawyer-requests-empty">{t('lawyerPages.noHistoricalExamplesVisible')}</p>
        )}
      </section>
    </div>
  )
}

export default MyCases