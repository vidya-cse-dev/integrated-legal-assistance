
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { requireAuth, getAccessToken, logout } from "./authUtils";
import PlatformNavbar, { BrandMark } from "../components/PlatformNavbar";
import PreferenceControls from "../components/PreferenceControls";
import { API_BASE as API } from "./apiBase.js";
import { countOngoingCases } from "./dashboardStats.js";
import "./Dashboard.css";

const CONSULTATION_LOAD_ERROR = "Unable to load your consultation count.";

const services = [
  {
    icon: "chat",
    title: "assistant",
    description: "assistantDescription",
    action: "assistantAction",
    href: "/legal-query.html",
    color: "blue",
  },
  {
    icon: "search",
    title: "lawyer",
    description: "lawyerDescription",
    action: "lawyerAction",
    href: "/lawyers.html",
    color: "green",
  },
  {
    icon: "calendar",
    title: "consultations",
    description: "consultationDescription",
    action: "consultationAction",
    href: "/consultation.html",
    color: "orange",
  },
];

function Icon({ name, size = 24 }) {
  const common = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round",
    strokeLinejoin: "round",
    "aria-hidden": true,
  };

  const paths = {
    scale: (
      <>
        <path d="M12 3v18M5 6h14M7 6l-4 8h8L7 6Zm10 0-4 8h8l-4-8ZM8 21h8" />
      </>
    ),
    chat: (
      <>
        <path d="M21 11.5a7.5 7.5 0 0 1-7.5 7.5H7l-4 2v-5.5A7.5 7.5 0 1 1 21 11.5Z" />
        <path d="M8 9h8M8 13h5" />
      </>
    ),
    file: (
      <>
        <path d="M6 3h8l5 5v13H6z" />
        <path d="M14 3v6h5M9 13h7M9 17h7" />
      </>
    ),
    calendar: (
      <>
        <rect x="3" y="5" width="18" height="16" rx="2" />
        <path d="M16 3v4M8 3v4M3 10h18M8 14h2M14 14h2M8 17h2" />
      </>
    ),
    search: (
      <>
        <circle cx="10.5" cy="10.5" r="7" />
        <path d="m16 16 5 5" />
      </>
    ),
    user: (
      <>
        <circle cx="12" cy="7" r="4" />
        <path d="M4 21v-2a8 8 0 0 1 16 0v2" />
      </>
    ),
    bell: (
      <>
        <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
        <path d="M10 21h4" />
      </>
    ),
    logout: (
      <>
        <path d="M10 17l5-5-5-5M15 12H3" />
        <path d="M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7" />
      </>
    ),
    arrow: (
      <>
        <path d="M4 12h15M13 5l7 7-7 7" />
      </>
    ),
  };

  return <svg {...common}>{paths[name] || paths.scale}</svg>;
}

function StatCard({ icon, color, number, title, subtitle }) {
  return (
    <article className="stat-card">
      <div className={`stat-icon ${color}`}>
        <Icon name={icon} size={30} />
      </div>
      <div className="stat-details">
        <strong className="stat-number">{number}</strong>
        <h3>{title}</h3>
        <p>{subtitle}</p>
      </div>
    </article>
  );
}

export default function Dashboard() {
  const { t } = useTranslation()
  const [user, setUser] = useState(null);
  const [queries, setQueries] = useState([]);
  const [consultationCount, setConsultationCount] = useState(0);
  const [consultationRequests, setConsultationRequests] = useState([]);
  const [courtCases, setCourtCases] = useState([]);
  const [courtCasesLoading, setCourtCasesLoading] = useState(true);
  const [courtCasesError, setCourtCasesError] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [profileOpen, setProfileOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [feedbackConsultation, setFeedbackConsultation] = useState(null);
  const [feedbackRating, setFeedbackRating] = useState(0);
  const [feedbackComment, setFeedbackComment] = useState("");
  const [feedbackSubmitting, setFeedbackSubmitting] = useState(false);
  const [feedbackError, setFeedbackError] = useState("");
  const [feedbackNotice, setFeedbackNotice] = useState("");

  useEffect(() => {
    if (!user || feedbackConsultation) return undefined;
    const dismissedKey = `dismissedConsultationFeedback:${user.id || user.email}`;
    const dismissedIds = new Set(
      (sessionStorage.getItem(dismissedKey) || "").split(",").filter(Boolean)
    );
    const completedWithoutFeedback = consultationRequests.find((request) => (
      request.status === "Completed" &&
      request.lawyer_id &&
      !request.feedback_submitted &&
      !dismissedIds.has(String(request.id))
    ));
    if (!completedWithoutFeedback) return undefined;
    const timerId = window.setTimeout(() => {
      setFeedbackConsultation(completedWithoutFeedback);
      setFeedbackRating(0);
      setFeedbackComment("");
      setFeedbackError("");
    }, 0);
    return () => window.clearTimeout(timerId);
  }, [user, consultationRequests, feedbackConsultation]);

  useEffect(() => {
    let active = true;

    async function initialize() {
      try {
        const currentUser = await requireAuth(["public_user"]);
        if (!active || !currentUser) return;

        setUser(currentUser);

        const headers = {
          Authorization: `Bearer ${getAccessToken()}`,
        };

        const [queryResponse, consultationResponse] = await Promise.all([
          fetch(`${API}/api/v1/legal-queries/my`, { headers }),
          fetch(`${API}/api/v1/consultations/my`, { headers }),
        ]);

        if (queryResponse.status === 401 || consultationResponse.status === 401) {
          logout();
          return;
        }

        if (!queryResponse.ok) {
          throw new Error("Unable to load your legal queries.");
        }

        if (!consultationResponse.ok) {
          throw new Error(CONSULTATION_LOAD_ERROR);
        }

        const queryData = await queryResponse.json();
        const consultationData = await consultationResponse.json();

        if (active) {
          setQueries(
            Array.isArray(queryData) ? queryData : queryData.queries ?? []
          );
          setConsultationCount(Number(consultationData.count) || 0);
          setConsultationRequests(consultationData.consultations || []);
        }
      } catch (err) {
        if (active) {
          setError(err.message || "Could not connect to the server.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    initialize();
    const statusRefresh = window.setInterval(async () => {
      if (!getAccessToken()) {
        window.clearInterval(statusRefresh);
        return;
      }
      try {
        const response = await fetch(`${API}/api/v1/consultations/my`, {
          headers: { Authorization: `Bearer ${getAccessToken()}` },
        });
        if (response.status === 401) {
          window.clearInterval(statusRefresh);
          logout();
          return;
        }
        if (!response.ok) return;
        const consultationData = await response.json();
        if (active) {
          setError((currentError) =>
            currentError === CONSULTATION_LOAD_ERROR ? "" : currentError
          );
          setConsultationCount(Number(consultationData.count) || 0);
          setConsultationRequests(consultationData.consultations || []);
        }
      } catch {
        // Keep the last known consultation status when the network is unavailable.
      }
    }, 10000);

    return () => {
      active = false;
      window.clearInterval(statusRefresh);
    };
  }, []);

  useEffect(() => {
    if (!user) return undefined;
    let active = true;
    async function refreshCourtCases() {
      const token = getAccessToken();
      if (!token) return;
      setCourtCasesLoading(true);
      try {
        const response = await fetch(`${API}/api/v1/cases/my-uploaded`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (response.status === 401) {
          logout();
          return;
        }
        const body = await response.json().catch(() => null);
        if (!response.ok) {
          throw new Error(body?.detail || "Unable to load your court case updates.");
        }
        if (active) {
          setCourtCases(body?.cases || []);
          setCourtCasesError("");
        }
      } catch (failure) {
        if (active) setCourtCasesError(failure.message || "Unable to load your court case updates.");
      } finally {
        if (active) setCourtCasesLoading(false);
      }
    }

    refreshCourtCases();
    const intervalId = window.setInterval(refreshCourtCases, 15000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [user]);

  async function refreshQueries() {
    if (refreshing) return
    setRefreshing(true)
    setCourtCasesLoading(true)
    setError("")
    try {
      const headers = {
        Authorization: `Bearer ${getAccessToken()}`,
      };

      const [queryResponse, consultationResponse, courtCaseResponse] = await Promise.all([
        fetch(`${API}/api/v1/legal-queries/my`, { headers }),
        fetch(`${API}/api/v1/consultations/my`, { headers }),
        fetch(`${API}/api/v1/cases/my-uploaded`, { headers }),
      ]);

      if (
        queryResponse.status === 401 ||
        consultationResponse.status === 401 ||
        courtCaseResponse.status === 401
      ) {
        logout();
        return;
      }

      if (!queryResponse.ok || !consultationResponse.ok || !courtCaseResponse.ok) {
        throw new Error("Unable to refresh dashboard data.");
      }

      const [queryData, consultationData, courtCaseData] = await Promise.all([
        queryResponse.json(),
        consultationResponse.json(),
        courtCaseResponse.json(),
      ]);

      setQueries(
        Array.isArray(queryData) ? queryData : queryData.queries ?? []
      );
      setConsultationCount(Number(consultationData.count) || 0);
      setConsultationRequests(consultationData.consultations || []);
      setCourtCases(Array.isArray(courtCaseData?.cases) ? courtCaseData.cases : []);
      setCourtCasesError("");
    } catch (err) {
      setError(err.message || "Unable to refresh dashboard data.");
      setCourtCasesError(
        err.message || "Unable to load your court case updates."
      );
    } finally {
      setCourtCasesLoading(false);
      setRefreshing(false);
    }
  }

  function dismissFeedbackPrompt() {
    if (!feedbackConsultation || !user) return;
    const dismissedKey = `dismissedConsultationFeedback:${user.id || user.email}`;
    const dismissedIds = new Set(
      (sessionStorage.getItem(dismissedKey) || "").split(",").filter(Boolean)
    );
    dismissedIds.add(String(feedbackConsultation.id));
    sessionStorage.setItem(dismissedKey, [...dismissedIds].join(","));
    setFeedbackConsultation(null);
  }

  function openFeedbackPrompt(request) {
    if (!user) return;
    const dismissedKey = `dismissedConsultationFeedback:${user.id || user.email}`;
    const dismissedIds = new Set(
      (sessionStorage.getItem(dismissedKey) || "").split(",").filter(Boolean)
    );
    dismissedIds.delete(String(request.id));
    sessionStorage.setItem(dismissedKey, [...dismissedIds].join(","));
    setFeedbackConsultation(request);
    setFeedbackRating(0);
    setFeedbackComment("");
    setFeedbackError("");
  }

  async function submitConsultationFeedback(event) {
    event.preventDefault();
    if (!feedbackConsultation || !feedbackRating) {
      setFeedbackError(t("userDashboard.feedbackRatingRequired"));
      return;
    }
    setFeedbackSubmitting(true);
    setFeedbackError("");
    try {
      const response = await fetch(
        `${API}/api/v1/consultations/${feedbackConsultation.id}/feedback`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${getAccessToken()}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            rating: feedbackRating,
            comment: feedbackComment,
          }),
        },
      );
      const body = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(body?.detail || t("userDashboard.feedbackSubmitFailed"));
      }
      setConsultationRequests((previous) => previous.map((request) => (
        request.id === feedbackConsultation.id
          ? {
            ...request,
            feedback_submitted: true,
            feedback_rating: body.rating,
          }
          : request
      )));
      setFeedbackNotice(t("userDashboard.feedbackSaved"));
      setFeedbackConsultation(null);
    } catch (failure) {
      setFeedbackError(failure.message || t("userDashboard.feedbackSubmitFailed"));
    } finally {
      setFeedbackSubmitting(false);
    }
  }

  if (!user) {
    return (
      <div className="dashboard-loading">
        <BrandMark size={42} />
        <p>{t('userDashboard.loading')}</p>
        {error && <p className="dashboard-error">{error}</p>}
      </div>
    );
  }

  const name = user.full_name || user.name || "User";
  const firstName = name.split(" ")[0];

  const pendingQueries = queries.filter(
    (q) => (q.status || "").toLowerCase() !== "answered"
  ).length;
  const updatedConsultations = consultationRequests.filter(
    (request) => request.status !== 'Pending'
  );
  const notificationCount = pendingQueries + updatedConsultations.length;
  const ongoingCaseCount = countOngoingCases(courtCases, consultationRequests);

  return (
    <div className="user-dashboard dashboard-without-sidebar">
      <PlatformNavbar className="dashboard-topbar" homeHref="/dashboard.html">
        <div className="topbar-actions">
          <div className="dashboard-action-wrapper">
            <button
              className="topbar-icon"
              aria-label={t('userDashboard.notifications')}
              aria-expanded={notificationsOpen}
              onClick={() => {
                setNotificationsOpen(!notificationsOpen);
                setProfileOpen(false);
              }}
            >
              <Icon name="bell" size={25} />
              {notificationCount > 0 && (
                <span className="notification-badge">{notificationCount}</span>
              )}
            </button>

            {notificationsOpen && (
              <div className="notification-dropdown">
                <strong>{t('userDashboard.notifications')}</strong>
                <p>
                  {pendingQueries
                    ? t(pendingQueries === 1 ? 'userDashboard.queryAwaitingOne' : 'userDashboard.queryAwaitingMany', { count: pendingQueries })
                    : updatedConsultations.length
                      ? t(updatedConsultations.length === 1 ? 'userDashboard.consultationUpdateOne' : 'userDashboard.consultationUpdateMany', { count: updatedConsultations.length })
                      : t('userDashboard.allCaughtUp')}
                </p>
                {updatedConsultations.slice(0, 5).map((request) => (
                  <p className="consultation-notification" key={request.id}>
                    {t('userDashboard.requestStatus', {
                      lawyer: request.lawyer_name || t('userDashboard.aLawyer'),
                      status: t(`lawyerPages.status.${request.status.toLowerCase()}`, { defaultValue: request.status.toLowerCase() }),
                    })}
                  </p>
                ))}
                <a href="/legal-query.html">{t('userDashboard.viewQueries')} →</a>
              </div>
            )}
          </div>

          <div className="dashboard-action-wrapper">
            <button
              className="profile-trigger"
              aria-label={t('userDashboard.openProfile')}
              aria-expanded={profileOpen}
              onClick={() => {
                setProfileOpen(!profileOpen);
                setNotificationsOpen(false);
              }}
            >
              <span className="avatar-small">
                {firstName[0]?.toUpperCase()}
              </span>
            </button>

            {profileOpen && (
              <div className="profile-dropdown">
                <div className="dropdown-user">
                  <span className="avatar-small">
                    {firstName[0]?.toUpperCase()}
                  </span>
                  <div>
                    <strong>{name}</strong>
                    <small>{user.email}</small>
                  </div>
                </div>

                <a href="/profile.html">
                  <Icon name="user" size={18} />
                  {t('profilePage.title')}
                </a>
                <button onClick={logout}>
                  <Icon name="logout" size={18} />
                  {t('userDashboard.logout')}
                </button>
              </div>
            )}
          </div>

          <PreferenceControls />

          <button
            className="topbar-logout"
            onClick={logout}
            aria-label={t('userDashboard.logout')}
            title={t('userDashboard.logout')}
          >
            <Icon name="logout" size={30} />
          </button>
        </div>
      </PlatformNavbar>

      <main className="dashboard-body">
        <section className="dashboard-welcome">
          <h1>
            {t('userDashboard.welcomeBack', { name: firstName })}
          </h1>
          <p>
            {t('userDashboard.intro')}
          </p>
        </section>

        {error && <p className="dashboard-error">{error}</p>}

        <section className="stats-grid">
          <StatCard
            icon="file"
            color="blue"
            number={loading ? "…" : queries.length}
            title={t('userDashboard.legalQueries')}
            subtitle={t('userDashboard.totalQueries')}
          />
          <StatCard
            icon="calendar"
            color="green"
            number={loading ? "…" : consultationCount}
            title={t('userDashboard.consultations')}
            subtitle={t('userDashboard.upcomingPast')}
          />
          <StatCard
            icon="scale"
            color="orange"
            number={courtCasesLoading ? "…" : courtCasesError ? "!" : ongoingCaseCount}
            title={t('userDashboard.ongoingCases')}
            subtitle={courtCasesError
              ? t('userDashboard.caseUpdatesUnavailable')
              : t('userDashboard.casesAndConsultationsInProgress')}
          />
          <StatCard
            icon="bell"
            color="purple"
            number={loading ? "…" : notificationCount}
            title={t('userDashboard.notifications')}
            subtitle={t('userDashboard.queryUpdates')}
          />
        </section>

        <section className="consultation-updates" aria-labelledby="consultation-updates-title">
          <div className="section-heading-row">
            <h2 id="consultation-updates-title">{t('userDashboard.consultationRequests')}</h2>
            <button
              type="button"
              className="consultation-refresh"
              onClick={refreshQueries}
              disabled={refreshing}
              aria-busy={refreshing}
            >
              {refreshing
                ? t('userDashboard.refreshing')
                : t('userDashboard.refreshStatus')}
            </button>
          </div>
          {feedbackNotice && <p className="feedback-notice" role="status">{feedbackNotice}</p>}
          {consultationRequests.length === 0 ? (
            <p className="consultation-updates-empty">{t('userDashboard.noConsultationRequests')}</p>
          ) : (
            <div className="consultation-update-list">
              {consultationRequests.map((request) => (
                <article
                  className={`consultation-update-row${request.status === "Completed" ? " consultation-feedback-row" : ""}`}
                  key={request.id}
                >
                  <div>
                    <strong>{request.lawyer_name || t('userDashboard.generalConsultation')}</strong>
                    <p>{request.subject}</p>
                    <small>{new Date(request.requested_date).toLocaleString()}</small>
                  </div>
                  <span className={`consultation-update-status status-${request.status.toLowerCase()}`}>
                    {request.status}
                  </span>
                  {request.status === "Completed" && request.lawyer_id && (
                    request.feedback_submitted ? (
                      <span className="consultation-feedback-rating" aria-label={t("userDashboard.yourRating", {
                        rating: request.feedback_rating,
                      })}>
                        ★ {request.feedback_rating}/5
                      </span>
                    ) : (
                      <button
                        type="button"
                        className="feedback-open-button"
                        onClick={() => openFeedbackPrompt(request)}
                      >
                        {t("userDashboard.leaveFeedback")}
                      </button>
                    )
                  )}
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="consultation-updates" aria-labelledby="court-case-updates-title">
          <div className="section-heading-row">
            <h2 id="court-case-updates-title">{t('userDashboard.courtCaseUpdates')}</h2>
          </div>
          {courtCasesError ? (
            <p className="dashboard-error" role="alert">{courtCasesError}</p>
          ) : courtCases.length === 0 ? (
            <p className="consultation-updates-empty">{t('userDashboard.noCourtCases')}</p>
          ) : (
            <div className="consultation-update-list">
              {courtCases.map((caseItem) => (
                <article className="consultation-update-row" key={`${caseItem.dataset_filename}:${caseItem.case_number}`}>
                  <div>
                    <strong>{caseItem.title}</strong>
                    <p>{caseItem.case_number} · {caseItem.case_type} · {caseItem.court_name}</p>
                    <small>{caseItem.decision_date ? t('userDashboard.decisionDate', { date: caseItem.decision_date }) : t('userDashboard.dataset', { filename: caseItem.dataset_filename })}</small>
                  </div>
                  <span className={`consultation-update-status status-${caseItem.status}`}>
                    {t(`userDashboard.caseStatus.${caseItem.status.toLowerCase()}`, {
                      defaultValue: caseItem.status.replaceAll('_', ' '),
                    })}
                  </span>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="services-section">
          <div className="section-heading-row">
            <h2>{t('userDashboard.services')}</h2>
          </div>

          <div className="service-grid">
            {services.map((service) => (
              <article className="service-card" key={service.title}>
                <div className={`service-icon ${service.color}`}>
                  <Icon name={service.icon} size={34} />
                </div>
                <h3>{t(`userDashboard.${service.title}`)}</h3>
                <p>{t(`userDashboard.${service.description}`)}</p>
                <a
                  href={service.href}
                  className={`service-action ${service.color}`}
                >
                  {t(`userDashboard.${service.action}`)} <Icon name="arrow" size={17} />
                </a>
              </article>
            ))}
          </div>
        </section>

        <section className="legal-banner legal-banner-centered">
          <div className="legal-banner-content">
            <span className="banner-eyebrow">{t('userDashboard.knowRights')}</span>
            <h2>
              {t('userDashboard.guidanceMade')} <span>{t('userDashboard.simple')}</span>
            </h2>
            <p>
              {t('userDashboard.bannerDescription')}
            </p>
            <a href="/legal-query.html" className="banner-button">
              {t('userDashboard.exploreServices')} <Icon name="arrow" size={18} />
            </a>
          </div>
        </section>

        <section className="recent-queries">
          <div className="section-heading-row">
            <h2>{t('userDashboard.recentQueries')}</h2>
            <button
              onClick={refreshQueries}
              disabled={refreshing}
              aria-busy={refreshing}
            >
              {refreshing
                ? t('userDashboard.refreshing')
                : `${t('userDashboard.refresh')} ↻`}
            </button>
          </div>

          {loading ? (
            <p className="muted-text">{t('userDashboard.loadingQueries')}</p>
          ) : queries.length === 0 ? (
            <div className="recent-empty">
              <p>{t('userDashboard.noQueries')}</p>
              <a href="/legal-query.html">{t('userDashboard.askFirst')} →</a>
            </div>
          ) : (
            <div className="recent-query-list">
              {queries.slice(0, 3).map((query, index) => (
                <article className="recent-query" key={query.id ?? index}>
                  <div>
                    <strong>{query.category || "General"}</strong>
                    <p>
                      {query.question ||
                        query.description ||
                        t('userDashboard.querySubmitted')}
                    </p>
                  </div>
                  <span className="query-status">
                    {query.status || "Submitted"}
                  </span>
                </article>
              ))}
            </div>
          )}
        </section>

        <footer className="dashboard-footer">
          <strong>
            <Icon name="scale" size={19} /> NyayaMarga
          </strong>
          <span>
            {t('userDashboard.footerDisclaimer')}
          </span>
        </footer>
      </main>
      {feedbackConsultation && (
        <div className="feedback-modal-backdrop">
          <section
            className="feedback-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="feedback-modal-title"
          >
            <button
              type="button"
              className="feedback-modal-close"
              aria-label={t("userDashboard.feedbackNotNow")}
              onClick={dismissFeedbackPrompt}
            >
              ×
            </button>
            <h2 id="feedback-modal-title">{t("userDashboard.feedbackTitle")}</h2>
            <p>{t("userDashboard.feedbackPrompt", {
              lawyer: feedbackConsultation.lawyer_name || t("userDashboard.aLawyer"),
            })}</p>
            <form onSubmit={submitConsultationFeedback}>
              <fieldset className="feedback-rating-options">
                <legend>{t("userDashboard.feedbackRatingLabel")}</legend>
                <div>
                  {[1, 2, 3, 4, 5].map((rating) => (
                    <button
                      type="button"
                      key={rating}
                      className={rating <= feedbackRating ? "selected" : ""}
                      aria-label={t("userDashboard.feedbackRatingOption", { rating })}
                      aria-pressed={feedbackRating === rating}
                      onClick={() => setFeedbackRating(rating)}
                    >
                      ★
                    </button>
                  ))}
                </div>
              </fieldset>
              <label className="feedback-comment-label">
                {t("userDashboard.feedbackComment")}
                <textarea
                  value={feedbackComment}
                  onChange={(event) => setFeedbackComment(event.target.value)}
                  maxLength={1000}
                  rows={4}
                />
              </label>
              {feedbackError && <p className="feedback-error" role="alert">{feedbackError}</p>}
              <div className="feedback-modal-actions">
                <button
                  type="button"
                  className="feedback-not-now"
                  onClick={dismissFeedbackPrompt}
                  disabled={feedbackSubmitting}
                >
                  {t("userDashboard.feedbackNotNow")}
                </button>
                <button
                  type="submit"
                  className="feedback-submit"
                  disabled={feedbackSubmitting || !feedbackRating}
                >
                  {feedbackSubmitting
                    ? t("userDashboard.feedbackSubmitting")
                    : t("userDashboard.feedbackSubmit")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
