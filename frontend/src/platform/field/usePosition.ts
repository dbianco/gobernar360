import { useCallback, useState } from 'react'

export type PositionState =
  | { status: 'none' }
  | { status: 'taking' }
  | { status: 'taken'; latitude: number; longitude: number; accuracy: number }
  | { status: 'denied' }

/** The place the phone says it is at: asked for only when somebody asks, never followed. */
export function usePosition() {
  const [state, setState] = useState<PositionState>({ status: 'none' })

  const take = useCallback(() => {
    if (!navigator.geolocation) {
      setState({ status: 'denied' })
      return
    }
    setState({ status: 'taking' })
    navigator.geolocation.getCurrentPosition(
      ({ coords }) =>
        setState({
          status: 'taken',
          latitude: coords.latitude,
          longitude: coords.longitude,
          accuracy: coords.accuracy,
        }),
      () => setState({ status: 'denied' }),
      { enableHighAccuracy: true, timeout: 20_000, maximumAge: 0 },
    )
  }, [])

  const clear = useCallback(() => setState({ status: 'none' }), [])
  return { state, take, clear }
}
