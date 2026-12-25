import { useOutletContext } from 'react-router'
import type { Case, Schema, Sketch } from './types'

/** What the case page shares with its tabs. */
export interface CaseContext {
  case: Case
  schema: Schema
  sketches: Sketch[]
  /** Fetch the case and its sketches again after something changed. */
  refresh: () => void
}

export const useCase = () => useOutletContext<CaseContext>()
