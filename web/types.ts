import type { components } from './generated/schema';

// The API serializes defaults and nullable fields in every response.
export type Incident = Required<components['schemas']['Incident']>;
export type Status = Incident['status'];
export type Evidence = components['schemas']['Evidence'];
export type AuditEvent = components['schemas']['AuditEvent'];
export type Proposal = components['schemas']['Proposal'];
export type Deployment = components['schemas']['Deployment'];
export interface Session {
  access?: 'operator' | 'pending';
  owner: string;
  display_name: string;
  mode: 'local' | 'cloud';
}
export const activeStatuses = new Set<Status>(['queued', 'investigating', 'executing']);
export const statusLabels: Record<Status, string> = {
  queued: 'Queued',
  investigating: 'Investigating',
  awaiting_approval: 'Awaiting approval',
  executing: 'Recovering',
  verified: 'Recovery verified',
  no_action: 'No change needed',
  needs_review: 'Needs review',
  rejected: 'Change rejected',
  expired: 'Approval expired',
  blocked: 'Change prevented',
  failed: 'Investigation stopped',
};
