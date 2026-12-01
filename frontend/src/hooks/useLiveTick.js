import { useEffect, useState } from 'react'

export const LIVE_REFRESH_MS = 30_000
const MIN_GAP_MS = 5_000 // don't refetch on focus if we just did

/**
 * A counter that goes up every `intervalMs` while the tab is visible, and right away
 * when the person comes back to the tab. Add it to a data-loading effect's
 * dependencies so the figures on screen stay live without a page reload.
 */
export default function useLiveTick(intervalMs = LIVE_REFRESH_MS) {
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let last = Date.now()
    const bump = () => {
      last = Date.now()
      setTick((n) => n + 1)
    }
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') bump()
    }, intervalMs)
    const onReturn = () => {
      if (document.visibilityState === 'visible' && Date.now() - last > MIN_GAP_MS) bump()
    }
    document.addEventListener('visibilitychange', onReturn)
    window.addEventListener('focus', onReturn)
    return () => {
      clearInterval(id)
      document.removeEventListener('visibilitychange', onReturn)
      window.removeEventListener('focus', onReturn)
    }
  }, [intervalMs])

  return tick
}
