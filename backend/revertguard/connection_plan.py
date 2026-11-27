"""Reviewable connection plans. Generating a plan performs no AWS operation."""

from .projects import connection_digest, event_source_arn, resource_arn


def connection_plan(project, releases):
    connection = project.connection
    arn = resource_arn(project)
    read = [
        {
            "Effect": "Allow",
            "Action": ["logs:FilterLogEvents"],
            "Resource": [
                f"arn:aws:logs:{project.region}:{project.account_id}:log-group:{project.log_group}:*"
            ],
        }
    ]
    requirements = [
        "Implement the listed read-only health handlers. Lambda probes send only a "
        "fixed check name; HTTPS probes perform GET requests.",
        (
            "Review the exact development resources and the synthesized "
            "infrastructure before deploying."
        ),
        "Deploy a dedicated fixed-tool Gateway and managed harness for this project.",
        "Keep operator approval, expiry, project revision and deployment preconditions enabled.",
        (
            "Save a healthy release and verify it while serving traffic "
            "before protecting a new deployment."
        ),
    ]
    match connection.kind:
        case "lambda":
            read.extend(
                [
                    {"Effect": "Allow", "Action": ["lambda:GetAlias"], "Resource": [arn]},
                    {
                        "Effect": "Allow",
                        "Action": ["lambda:InvokeFunction"],
                        "Resource": [
                            f"{arn}:{connection.alias}",
                            *[f"{arn}:{row.version}" for row in releases],
                        ],
                    },
                ]
            )
            write = [{"Effect": "Allow", "Action": ["lambda:UpdateAlias"], "Resource": [arn]}]
        case "ecs":
            read.extend(
                [
                    {"Effect": "Allow", "Action": ["ecs:DescribeServices"], "Resource": [arn]},
                    {
                        "Effect": "Allow",
                        "Action": ["ecs:DescribeTaskDefinition"],
                        "Resource": [row.version for row in releases],
                    },
                ]
            )
            write = [
                {
                    "Effect": "Allow",
                    "Action": ["ecs:UpdateService"],
                    "Resource": [arn],
                    "Condition": {
                        "ArnEquals": {"ecs:task-definition": [row.version for row in releases]}
                    },
                }
            ]
            roles = sorted(
                {
                    value
                    for row in releases
                    for key, value in row.artifact.items()
                    if key.endswith("role_arn") and value
                }
            )
            if roles:
                write.append(
                    {
                        "Effect": "Allow",
                        "Action": ["iam:PassRole"],
                        "Resource": roles,
                        "Condition": {
                            "StringEquals": {"iam:PassedToService": "ecs-tasks.amazonaws.com"}
                        },
                    }
                )
            requirements.extend(
                [
                    "Pin every container image with @sha256 in the task definition.",
                    (
                        "All CI deployments must hold the shared deployment guard until "
                        "the service is stable. ECS has no compare-and-swap update API."
                    ),
                ]
            )
        case "codedeploy":
            read.extend(
                [
                    {
                        "Effect": "Allow",
                        "Action": ["codedeploy:GetDeploymentGroup"],
                        "Resource": [arn],
                    },
                    {
                        "Effect": "Allow",
                        "Action": ["codedeploy:GetDeployment"],
                        "Resource": [arn],
                    },
                ]
            )
            for release in releases:
                location = release.artifact["s3_location"]
                read.append(
                    {
                        "Effect": "Allow",
                        "Action": ["s3:GetObjectVersion"],
                        "Resource": [f"arn:aws:s3:::{location['bucket']}/{location['key']}"],
                        "Condition": {"StringEquals": {"s3:VersionId": location["version"]}},
                    }
                )
            write = [
                {
                    "Effect": "Allow",
                    "Action": ["codedeploy:CreateDeployment"],
                    "Resource": [arn],
                }
            ]
            application = (
                f"arn:aws:codedeploy:{project.region}:{project.account_id}:"
                f"application:{connection.application}"
            )
            read.extend(
                [
                    {
                        "Effect": "Allow",
                        "Action": ["codedeploy:GetApplicationRevision"],
                        "Resource": [application],
                    },
                    {
                        "Effect": "Allow",
                        "Action": ["codedeploy:GetDeploymentConfig"],
                        "Resource": [
                            f"arn:aws:codedeploy:{project.region}:{project.account_id}:deploymentconfig:CodeDeployDefault.OneAtATime"
                        ],
                    },
                ]
            )
            write.append(
                {
                    "Effect": "Allow",
                    "Action": ["codedeploy:RegisterApplicationRevision"],
                    "Resource": [application],
                }
            )
            requirements.extend(
                [
                    (
                        "Use the EC2/On-Premises CodeDeploy platform and versioned S3 "
                        "bundles; no SSH commands are accepted."
                    ),
                    (
                        "All CI deployments must hold the shared deployment guard until "
                        "CodeDeploy finishes. CodeDeploy has no compare-and-swap creation"
                        " API."
                    ),
                ]
            )
        case "cloudfront":
            read.extend(
                [
                    {
                        "Effect": "Allow",
                        "Action": ["cloudfront:GetDistribution"],
                        "Resource": [arn],
                    },
                    {
                        "Effect": "Allow",
                        "Action": ["s3:GetBucketPolicy", "s3:GetBucketVersioning"],
                        "Resource": [f"arn:aws:s3:::{connection.bucket}"],
                    },
                    {
                        "Effect": "Allow",
                        "Action": ["s3:GetObject", "s3:GetObjectVersion"],
                        "Resource": [
                            f"arn:aws:s3:::{connection.bucket}{row.version}/*" for row in releases
                        ],
                    },
                ]
            )
            write = [
                {
                    "Effect": "Allow",
                    "Action": ["cloudfront:UpdateDistribution", "cloudfront:CreateInvalidation"],
                    "Resource": [arn],
                }
            ]
            requirements.extend(
                [
                    (
                        "Upload each release into a separate prefix, with release.json "
                        "listing each asset's path and S3 version_id."
                    ),
                    (
                        "Enable S3 versioning. Seal each saved prefix with unconditional "
                        "bucket-policy Deny rules for PutObject, DeleteObject and "
                        "DeleteObjectVersion against Principal *."
                    ),
                    (
                        "Use one S3 origin and the default cache behavior. Recovery "
                        "changes only OriginPath with IfMatch and invalidates cached "
                        "viewer paths."
                    ),
                ]
            )
    return {
        "schema": "revertguard-connection/1",
        "project_key": project.key,
        "configuration_sha256": connection_digest(project),
        "project": project.model_dump(),
        "releases": [row.model_dump() for row in releases],
        "read_policy": {
            "Version": "2012-10-17",
            "Statement": [row for row in read if row["Resource"]],
        },
        "executor_policy": {"Version": "2012-10-17", "Statement": write},
        "event_sources": [event_source_arn(project, source) for source in project.event_sources],
        "requirements": requirements,
        "mode": project.mode,
        "reviewed": False,
    }
