// Alias legibles sobre `types.ts`. Al regenerar types.ts con `npm run gen:types`
// este archivo no cambia, salvo que el backend renombre un schema.
import type { components } from './types.ts'

type Schemas = components['schemas']

export type HealthResponse = Schemas['HealthResponse']
export type ProfilePolicy = Schemas['ProfilePolicy']
export type AgentProfile = Schemas['AgentProfile']
export type Memory = Schemas['Memory']
export type GraphNode = Schemas['GraphNode']
export type GraphEdge = Schemas['GraphEdge']
export type GraphResponse = Schemas['GraphResponse']
