# RevertGuard user manual

RevertGuard helps you decide whether to restore an earlier release when a deployment breaks a service. You deploy your software through your usual pipeline. RevertGuard investigates a connected service, shows the evidence, and asks a signed-in operator to approve a specific rollback. After approval, it checks whether the service recovered.

| What you want to do                              | Where to go                                                         |
| ------------------------------------------------ | ------------------------------------------------------------------- |
| See a real example without an account            | [Public Evidence page](https://d2djp5uky1a2hf.cloudfront.net/proof) |
| Sign in for the first time                       | [RevertGuard home page](https://d2djp5uky1a2hf.cloudfront.net/)     |
| Check service health or find an earlier incident | [Dashboard](https://d2djp5uky1a2hf.cloudfront.net/app/dashboard)    |
| Investigate the built-in Checkout API            | [Workspace](https://d2djp5uky1a2hf.cloudfront.net/app)              |
| Connect your own application                     | [Projects](https://d2djp5uky1a2hf.cloudfront.net/app/projects)      |

## 1. Sign in

**Existing operator.** Open the home page, choose **Sign in**, and enter your RevertGuard email and password on the Cognito page. Use your temporary password if you received an invitation. Follow the password-change prompt, then enter the current six-digit code from your authenticator. A normal sign-in opens **Dashboard**. Signing in from an incident or project link returns you there. Complete the redirect in the same browser tab.

**New user.** When public registration is open, choose **Create account** on the home page. Enter your email and choose a password. Enter the confirmation code sent to your email. At authenticator setup, scan the QR code with your authenticator app and enter its current six-digit code on the sign-in page. Keep passwords, QR codes and verification codes private.

**Waiting for owner approval** means sign-in succeeded. Ask the RevertGuard owner to approve your verified email. After approval, choose **Sign in again** on that page to obtain workspace access and return to the link you opened. You can also choose **Sign out** and come back later.

There are five places for new accounts in this rollout. An unfinished registration holds its place while you verify your email. If you see **Registration is full. Existing users can still sign in.**, use **Sign in** for an existing account. The owner can also close registration while updating the service. Password reset uses the **Forgot your password?** link and does not consume another place.

The website uses its own operator login. Use the browser for investigation and approval. AWS owner tasks such as IAM setup and connection activation use the AWS console or the reviewed deployment workflow. To end your workspace session, choose **Sign out** at the top right.

## 2. Read a completed recovery

For a first visit, open the public **Evidence** page and find **Recorded AWS recovery**. On **November 26, 2026**, RevertGuard recorded the development Checkout API moving from Lambda version **9** back to **8**. The **checkout**, **pricing** and **contract** checks all passed on version 8. Open the screenshot to see the recorded result. The page also labels request-screening tests and local simulations separately.

To inspect your own records, open **Dashboard → Incident history**, select **All dates**, then search for your service or incident description. Open the incident title to see its evidence and **Activity**. Reading a record uses no new investigation allowance.

## 3. Investigate a deployment problem

1. On **Dashboard**, find the affected service under **Your services** and choose **Open workspace**. The main **Workspace** link opens the built-in Checkout API. Use the service row for a project you connected yourself.
2. If an alarm or pipeline already created an incident, open it from **Needs your attention** or **Incident history**. To report a new failure, find the **What went wrong?** box. When viewing an existing incident, choose **New investigation** to show the form.
3. Check the **Service** field. Describe the symptom, when it began, and what the logs actually say. The following example fits a checkout deployment with a missing pricing configuration.

   > Checkout API began returning HTTP 500 after the latest deployment. The logs report that pricing configuration is missing. Investigate checkout-dev.

4. Choose **Investigate incident** once. Follow the status in **Investigation** and the timestamps in **Activity**. Expand the deployment snapshot, recent errors or approved recovery procedure to inspect the evidence.

With a configured failure signal, a CloudWatch alarm or CodePipeline failure can start step 4 automatically. A failed build can leave the previous release running successfully. In that case, investigate the pipeline failure itself. A healthy running service may produce **No change needed**.

```mermaid
flowchart TD
    A["Operator reports a failure"] --> I["Investigate the connected service"]
    B["Configured alarm or pipeline event"] --> I
    I --> D{"Does the evidence support a rollback?"}
    D -->|No| N["Record the outcome for review or close with no change"]
    D -->|Yes| P["Show the exact recovery proposal"]
    P --> H{"Operator decision"}
    H -->|Reject or let expire| X["Close the proposal"]
    H -->|Approve in time| C["Recheck the release and deployment revision"]
    C -->|State changed| R["Stop for review"]
    C -->|Checks pass| E["Restore the saved release once"]
    E --> V{"Do the recovery checks pass?"}
    V -->|Yes| S["Recovery verified"]
    V -->|Failed or uncertain| R
```

## 4. Approve a rollback and verify the result

1. Open **Dashboard → Needs your attention → Review proposal**. In **Workspace**, you can also select the incident from **Recent incidents**. The approval buttons appear on the selected incident.
2. Read **Recovery proposal**. Check the service, environment, region, current version, proposed healthy version, and revision. The revision identifies the deployment state that was reviewed. In the recorded example, the proposal applied to the `dev` alias of `revertguard-checkout-dev` in `us-east-1`, from **v9 to v8**.
3. If you intend that exact change, choose **Approve rollback** once before the five-minute approval window ends. Choose **Reject proposal** if the change is inappropriate. Approval authorizes a real change in **AWS sandbox**.
4. Keep the same incident open. **Recovering** means the operation is under way. **Recovery verified** identifies a successful AWS result. **Healthy state restored.** is also used in the simulator. Check the restored version and the number of checks passed. On Dashboard, **Your services** shows the recorded health and release.

| If you see                                        | What to do                                                                                                                                                                                                           |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **No recovery proposed**                          | If Dashboard has a pending approval, open that specific incident. Otherwise read the investigation outcome.                                                                                                          |
| **Approval expired** or **Change rejected**       | The proposal is closed. If the service is still failing, inspect its current state before starting a new investigation.                                                                                              |
| **Change prevented** or **Investigation stopped** | Read the reason and Activity. For a recurring failure, give the incident link to the project operator.                                                                                                               |
| **Needs review** after approval                   | The provider may already have applied the change. Reopen the same incident to check its recorded outcome. Have the project operator inspect the deployment and verification checks before attempting another change. |
| **Exhausted · existing records remain available** | Use Incident history or public Evidence. Ask the deployment owner about the investigation allowance if a new live investigation is necessary.                                                                        |

## 5. Connect your own website or service

Register one **development or staging deployment** per project. Choose the platform that actually serves your software. For example, a React site served from S3 through CloudFront and an API running on Lambda are two connections. Database schema recovery and coordinated multi-service rollback are outside the supported workflow.

| Deployment platform        | What you connect                                | What a healthy release identifies                                 |
| -------------------------- | ----------------------------------------------- | ----------------------------------------------------------------- |
| Lambda API                 | Function name and alias                         | A published numeric function version                              |
| ECS containers             | Cluster and rolling service                     | A task definition with container images pinned by digest          |
| EC2 with CodeDeploy        | Application and in-place deployment group       | An S3 bundle pinned by object version and ETag                    |
| S3 website with CloudFront | Distribution, origin, bucket and release prefix | A sealed release folder and manifest identifying the exact assets |

1. **Prepare a known-good release.** Keep an immutable release you have tested and the application's CloudWatch log group. Prepare three read-only checks for service health, business behavior, and the response your consumers expect. For checkout, a business check could validate a price and currency without placing an order.
2. **Register it.** In **Projects → Connect project**, choose the **Deployment platform** and **Environment**. The platform choice shows the AWS fields for that deployment. Choose **Development** or **Staging**, then enter the project details, AWS account and region, resource information, log group, and health checks. To enable detection, expand **Optional failure signals** and enter the exact alarm or pipeline name. Choose **Save connection**.
3. **Save the recovery version.** Under **Saved releases**, enter a release label and immutable version. Supply the artifact fields required for your platform, then choose **Save release**.
4. **Have the AWS owner activate the connection.** Choose **Download setup plan**. Give the plan privately to the owner to review resource permissions, inspect the infrastructure changes, and deploy the connection. Registering it in the website alone grants no AWS access. ECS and CodeDeploy also require every deployment writer, including CI, to use the project's shared deployment guard. [Detailed setup by platform](CONNECTING-PROJECTS.md)
5. **Verify and use it.** Choose **Use as healthy release**. Lambda can test a published version directly. For a website or other HTTP target, verify the healthy release while it is serving traffic. After setup, choose **Open recovery workspace**. The **Connection** panel lists outstanding requirements.

**Pause connection** stops new investigations and rollback decisions for that project. Existing records remain available in Dashboard history. Use **Resume connection** when the project is ready again.

## 6. How Bedrock participates

The AWS investigation worker uses Amazon Bedrock AgentCore and the Nova 2 Lite model to interpret the deployment state, recent errors, and the approved runbook. The model can recommend a change. The controller validates the proposal, and a separate executor acts on a signed-in operator's valid, single-use approval.

```mermaid
flowchart TD
    W["Investigation worker"] --> H["Bedrock AgentCore managed harness"]
    H --> M["Nova 2 Lite"]
    H --> G["AgentCore Gateway"]
    G --> T["Read deployment state, errors and runbook"]
    H -->|Recommendation| C["Controller validates proposal"]
    C --> P["RevertGuard shows proposal to operator"]
    P -->|Operator approves| A["Controller records approval in DynamoDB"]
    A --> E["Restricted rollback executor"]
    E --> V["Apply approved change and verify service"]
    V --> U["Write outcome and audit history"]
```

Bedrock Guardrails screen incident and evidence content. If the executor cannot verify the outcome, the incident remains available for review. A later read-only check can confirm the result without repeating the rollback. [AI architecture](architecture/ai-architecture.md) · [API guide](api/README.md)

## 7. Use Dashboard for ongoing work

- Use **Period** and **Project** above the dashboard to set the reporting window and service. In **Incident history**, use **Status** for a specific outcome or **All outcomes** to clear it. Use **All dates** to look beyond the reporting window.
- **Your services** shows each service's last recorded health, check time, current version and healthy version. Choose **Check health** for a fresh check when the button is available.
- **Incident history** lists ten incidents per page. Search by text and use **Previous** or **Next**. Expand **Recorded details** for a quick summary or choose the incident title for the full record.
- **Usage and analytics** shows investigation activity, reported model usage and timing. Open **Export** and choose **CSV** or **JSON** for the selected period and project, up to 500 indexed records. History search, status and **All dates** apply only to the history list. Exports omit free text, logs and approval data.

To use the selection menus with a keyboard, press **Enter** or **Space** to open one and use the arrow keys to move through its choices. Press **Enter** to apply the highlighted value or **Tab** to apply it and move to the next control. Press **Escape** to close the menu and keep the current value. In **Export**, use **Tab** to move between the format buttons.

## 8. Practice locally

To rehearse approval and recovery without changing an AWS service, use the local simulator. With Node.js 22.12 or later, Python 3.14 and uv installed, run these commands from the repository folder.

```sh
npm ci
uv sync --frozen --extra cloud
npm run dev
```

Open [the local app](http://127.0.0.1:5187), check that the header says **Local demo**, and choose **Open dashboard**. The simulator creates a local session without Cognito and uses a deterministic investigator without calling Bedrock. Open **Workspace** and follow sections 3 and 4. For a simulated project with a healthy release selected, **Projects → Simulate failed deployment** lets you practice the failure-signal path too.

For your own AWS installation, follow the [AWS setup and deployment guide](AWS-MIGRATION.md). Published live recovery evidence covers the `checkout-dev` Lambda deployment. Validate each additional connector against its own application and health checks before relying on it. [AWS validation checklist](testing/aws-live-validation.md)

## 9. Get help

Use the [troubleshooting guide](operations/troubleshooting.md) for sign-in loops, missing approval buttons, exhausted allowance, and uncertain recovery. For an incident that needs review, give the owning operator the incident link and its latest **Activity** entry.
