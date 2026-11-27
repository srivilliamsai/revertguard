export type Provider = 'lambda' | 'ecs' | 'codedeploy' | 'cloudfront';
export type Connection = { kind: Provider; [key: string]: string };
export interface HealthCheck {
  name: string;
  transport: 'lambda' | 'https';
  payload: Record<string, unknown>;
  expected: Record<string, unknown>;
  url?: string | null;
}
export interface Project {
  id: string;
  name: string;
  account_id: string;
  region: string;
  environment: 'development' | 'staging';
  connection: Connection;
  log_group: string;
  health_checks: HealthCheck[];
  event_sources: { kind: 'cloudwatch' | 'codepipeline'; name: string }[];
  revision: number;
  mode: 'local' | 'cloud';
  status: 'simulation' | 'pending_review' | 'active' | 'paused';
  healthy_release_id: string | null;
  readiness: string[];
}
export interface Release {
  id: string;
  label: string;
  version: string;
  verification: 'simulation' | 'unverified' | 'healthy' | 'unhealthy';
  verified_at: string | null;
}
export const providerNames: Record<Provider, string> = {
  lambda: 'Lambda API',
  ecs: 'ECS containers',
  codedeploy: 'EC2 with CodeDeploy',
  cloudfront: 'S3 website with CloudFront',
};
export const connectionFields: Record<Provider, { key: string; label: string; example: string }[]> =
  {
    lambda: [
      { key: 'function_name', label: 'Lambda function name', example: 'payments-dev' },
      { key: 'alias', label: 'Development alias', example: 'dev' },
    ],
    ecs: [
      { key: 'cluster', label: 'ECS cluster', example: 'development' },
      { key: 'service', label: 'ECS service', example: 'payments-dev' },
    ],
    codedeploy: [
      { key: 'application', label: 'CodeDeploy application', example: 'payments-dev' },
      { key: 'deployment_group', label: 'Development deployment group', example: 'development' },
    ],
    cloudfront: [
      { key: 'distribution_id', label: 'CloudFront distribution ID', example: 'E1234567890ABC' },
      { key: 'origin_id', label: 'Website origin ID', example: 'website' },
      { key: 'bucket', label: 'Release bucket', example: 'example-payments-dev' },
      { key: 'release_prefix', label: 'Saved release prefix', example: 'releases/' },
    ],
  };
export const projectStatus = {
  simulation: 'Local simulation',
  pending_review: 'Needs permission review',
  active: 'Connected',
  paused: 'Paused',
};
