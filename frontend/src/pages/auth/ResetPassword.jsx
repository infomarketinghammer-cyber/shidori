import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

import FormField, { Alert } from '../../components/ui/FormField'
import { useAuth } from '../../context/AuthContext'
import { resetPassword } from '../../services/api'
import { apiErrorMessage } from '../../utils/apiError'

/** Opened from the emailed link (/reset-password#token=…): choose a new password. */
export default function ResetPassword() {
  const { t } = useTranslation()
  const { logout } = useAuth()
  const navigate = useNavigate()
  const token = new URLSearchParams(useLocation().hash.slice(1)).get('token')

  const [form, setForm] = useState({ password: '', confirmPassword: '' })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const onChange = (e) => setForm((f) => ({ ...f, [e.target.name]: e.target.value }))

  const onSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (form.password.length < 8) return setError(t('auth.passwordTooShort'))
    if (form.password !== form.confirmPassword) return setError(t('auth.passwordMismatch'))

    setSubmitting(true)
    try {
      await resetPassword(token, form.password)
      logout()
      navigate('/login', { replace: true, state: { passwordReset: true } })
    } catch (err) {
      setError(apiErrorMessage(err, t))
      setSubmitting(false)
    }
  }

  return (
    <section className="mx-auto max-w-md">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <h1 className="text-2xl font-bold text-brand-700">{t('auth.reset.heading')}</h1>

        {token ? (
          <form onSubmit={onSubmit} className="mt-6 space-y-4">
            <Alert>{error}</Alert>
            <FormField
              label={t('auth.reset.newPassword')}
              type="password"
              name="password"
              autoComplete="new-password"
              required
              minLength={8}
              maxLength={64}
              hint={t('auth.passwordHint')}
              value={form.password}
              onChange={onChange}
            />
            <FormField
              label={t('auth.confirmPassword')}
              type="password"
              name="confirmPassword"
              autoComplete="new-password"
              required
              value={form.confirmPassword}
              onChange={onChange}
            />
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-brand-gradient px-5 py-2.5 font-medium text-white hover:brightness-110 disabled:opacity-60"
            >
              {submitting ? t('auth.reset.saving') : t('auth.reset.save')}
            </button>
          </form>
        ) : (
          <div className="mt-6">
            <Alert>{t('errors.auth.reset_invalid')}</Alert>
          </div>
        )}

        <p className="mt-6 text-center text-sm">
          <Link to="/forgot-password" className="font-medium text-brand-600 hover:underline">
            {t('auth.reset.askAgain')}
          </Link>
        </p>
      </div>
    </section>
  )
}
