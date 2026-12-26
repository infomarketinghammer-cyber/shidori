import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

import FormField, { Alert, SuccessNote } from '../../components/ui/FormField'
import { forgotPassword } from '../../services/api'
import { apiErrorMessage } from '../../utils/apiError'

/** Students and admins: ask for a password reset link by email. */
export default function ForgotPassword() {
  const { t } = useTranslation()
  const [identifier, setIdentifier] = useState('')
  const [error, setError] = useState('')
  const [sent, setSent] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  const onSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await forgotPassword(identifier.trim())
      setSent(true)
    } catch (err) {
      setError(apiErrorMessage(err, t))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="mx-auto max-w-md">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <h1 className="text-2xl font-bold text-brand-700">{t('auth.reset.forgotHeading')}</h1>

        {sent ? (
          <div className="mt-6">
            <SuccessNote>{t('auth.reset.sent')}</SuccessNote>
          </div>
        ) : (
          <>
            <p className="mt-1 text-sm text-slate-600">{t('auth.reset.forgotSubtitle')}</p>
            <form onSubmit={onSubmit} className="mt-6 space-y-4">
              <Alert>{error}</Alert>
              <FormField
                label={t('auth.identifier')}
                name="identifier"
                autoComplete="username"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
              />
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg bg-brand-gradient px-5 py-2.5 font-medium text-white hover:brightness-110 disabled:opacity-60"
              >
                {submitting ? t('auth.reset.sending') : t('auth.reset.send')}
              </button>
            </form>
          </>
        )}

        <p className="mt-6 text-center text-sm text-slate-600">{t('auth.reset.noEmail')}</p>
        <p className="mt-2 text-center text-sm">
          <Link to="/login" className="font-medium text-brand-600 hover:underline">
            {t('auth.reset.backToLogin')}
          </Link>
        </p>
      </div>
    </section>
  )
}
