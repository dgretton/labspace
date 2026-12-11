# Independent, revisable reconciliation

December 10 direction: reason from immutable observations and declared application
knowledge, independently of Nestbox's current fit. Produce a best-effort provisional
interpretation immediately, retain alternatives, and revise old interpretations as
evidence arrives. A previous decision is not evidence for itself. This supersedes
the earlier plan to require a current-estimate consistency gate before progress.

`PosteriorReconciler` is the reusable module. It imports only the standard library.
An application model defines conditions, explicit priors, observation validation
and a **joint likelihood**. Labspace's [point scene](../reconcile_plugins/point_scene.py)
supplies the first numerical model. Nestbox is an optional downstream consumer of
its correspondences, not the source of their truth.

For condition h and all presently available supported observations D:

    p(h | D, model) ∝ p(h | model) p(D | h, model)

Inference recomputes from the original prior and a canonical evidence set. It does
not multiply a new likelihood into an old posterior whose evidence may overlap.
Every declared condition remains eligible after every update, even after its
floating-point probability previously underflowed to zero. Exact condition ties
retain every tied ID; the lexicographically first ID is only a deterministic
representative. The joint MAP supplies a working interpretation immediately, without
a confidence threshold. Per-binding marginal probabilities retain alternatives;
independent marginal MAP choices are not combined into an impossible joint state.

Records have immutable IDs and original source IDs. Exact repeats deduplicate;
changed ID reuse and repeated original sources under new IDs refuse. Shared error
between distinct records must be in the model. An optional existing `Journal`
durably records accepted observations, binds the exact model and reconstructs the
same posterior on reopen. It executes no decisions. A changed model requires explicit
reconstruction from retained observations; no old posterior becomes its prior.
This journal profile is separate from the old gate-event viewer format.

## Numerical choice

The initial engine enumerates finite conditions and normalizes log probabilities.
The point model analytically integrates shared Gaussian errors and Gaussian frame
translations. This avoids Monte Carlo noise and particle extinction for the small
supported spaces. It includes the covariance determinant/normalization, not just
the best fitted residual. A block square-root QR reduction integrates standardized
Gaussian latents without constructing a covariance matrix quadratic in point count.
It computes the residual plus latent-prior penalty directly, avoiding subtraction
of nearly equal Woodbury quadratic terms. The determinant comes from the same
triangular factor and the original independent-noise blocks. All original evidence
is reconsidered in canonical ID order on every inference; the temporary reduction
is neither a persisted summary nor an updated prior. No small positive covariance
modes are dropped and no diagonal jitter is added. Softmax of the old heuristic site scores would **not** be
a justified posterior.

The supported measurement model is:

    y_i = R[h, frame] p[h, feature](observation_time_i)
          + t[h, frame] + Σ loading[i,k] error[k] + independent_noise[i]

Conditions explicitly declare feature bindings and proper rotations. Frame
translations have explicit Gaussian means/covariances and are jointly marginalized
across observations in that frame. Declared shared errors span all observations
using the same latent ID. Translation latents, declared shared errors and residual
noise are independent of one another in this model; cross-frame translation
dependence must be supplied as shared error rather than two independent priors.
All uncertainty is in the stated observation coordinates. No inferred sensor model,
default rotation, clock mapping, or assumed XR-reference identity is inserted.

Features may be static or have an explicit constant-velocity model on a named native
clock. Original integer observation time drives prediction; arrival time is absent
from inference. Frame/reference/generation must match the declared model. Unsupported
frames/bindings/clocks are retained with waiting reasons while supported observations
continue. Absence, clutter, contact and arbitrary motion need explicit likelihoods;
the first point model does not invent them. A generic model can supply other likelihoods.

The probabilities are exact **conditional on this finite declared model** within
floating-point error. They are not calibrated real-world confidence, a posterior over
unmodelled conditions, or continuous SE(3) integration. Finite rotations are explicit
hypotheses, not an automatically generated or certified rotation discretization.
Sampling/SMC or a probabilistic programming backend can be added for larger nonlinear
state spaces, with full-evidence rejuvenation and missed-mode diagnostics; none is
installed here. Enumeration provides a reference for evaluating those approximations.
See [Stan's finite-mixture discussion](https://mc-stan.org/docs/stan-users-guide/finite-mixtures.html)
for summation over finite alternatives.

## Use and Nestbox projection

```python
from reconcile import PosteriorReconciler
from reconcile_plugins.point_scene import PointSceneModel

model = PointSceneModel(explicit_scene_definition)
reasoner = PosteriorReconciler(model, journal=owned_optional_journal)
reasoner.submit(original_point_record)
posterior = reasoner.infer()  # Also works with no observations: explicit prior.
interpretation = model.interpretation(posterior)
```

The model schema and complete synthetic examples are in
[test_point_scene.py](../reconcile_plugins/test_point_scene.py). No existing empirical
hand-template fit is silently promoted into a raw-sensor likelihood.

[PointSceneSelection](../reconcile_plugins/point_scene_selection.py) projects this
reasoning onto existing `CorrespondenceClient` observations and immutable proposals.
It re-derives from all current authorized observations; old selections/proposals and
Nestbox estimates are not likelihood inputs. `publish(client, inputs, limit=16)`
appends missing proposals with exact retry identities. Use the same policy with the
existing `SelectionReconciler.step(policy)` to publish the complete current set of
available best-interpretation claims. Partial proposal delivery does not block others.
The policy owns the configured domain's selection; other proposals remain history,
not extra observations or automatically trusted interpretations.

```python
reader.poll()
inputs = reader.current_inputs()
if inputs is not None:
    scene_policy.publish(configured_client, inputs)
    selection_reconciler.step(scene_policy)
```

Setup still supplies the client, actual grants, exact spatial definition and model.
This projection currently requires matching static, fixed point features in the
spatial definition's gauge frame. The standalone model's moving features are not
projected into static Nestbox landmarks. No second client, substrate calls, pose
publication, hardware effect or current-fit gate is added. Existing observation
queues remain the independent measurement-delivery path. This adapter is an explicit
alternative to the conservative `DeclaredSiteSelection` profile; existing
`SiteRuntime` is not silently migrated to a fabricated scene model.

## Progress and consistency

Every informative prefix may produce a different answer. The promise is equivalent
final reasoning for the same model, observations and temporal relationships after
reordering, batching or restart—not an unchanged answer while data arrives. Historical
decision/publication IDs can differ because different provisional courses were taken.
Physical observation order can change the evidence; transport arrival order should
not change its interpretation. Novel observations may overturn earlier assignments.

The Nestbox selected-input operation now solves its available supported factors,
including partial ranges. `complete` and per-claim statuses report missing/invalid
coverage. Known source overlap excludes both conflicting claims; unrelated factors
continue. Malformed/unsupported numerical models and failed authorization remain
errors, not fabricated evidence. Convergence, observability and confidence are
distinct from whether a best-effort result is available. The existing exact-basis
reread and operation-age guards still apply to that particular API call.

The older gate reducer also now re-derives support from active claims rather than
privileging its first commitment. A retained contradiction cannot be forgotten by
a later agreeing claim. It remains a gate-event component, not the posterior engine.

## Bounds and checks

Core defaults: 1,024 records/8 MiB, configurable up to 10,000/64 MiB; model 2 MiB and
4,096 conditions. Point model: 256 conditions, 1,024 features, **10,000 point
observations**, 32 shared variables of dimension up to32. The application adapter
configures the core for 10,000 records/64 MiB; standalone core defaults remain
1,024/8 MiB unless explicitly raised. Points are sample slots, not wire packets.

The square-root path permits up to128 Gaussian latent dimensions per condition: the
nonzero covariance modes of referenced shared variables plus used frame translations.
Zero-loading columns still count; no approximate rank compression occurs. Reduction
uses batches of64 points and a triangular matrix of at most129 by129. For fixed
latent dimension its arithmetic grows linearly with retained point count (roughly
quadratically in latent dimension), in addition to validation and canonical ordering.
The original dense calculation remains available for at most128 supported points
when more latent dimensions are needed. Larger combinations refuse explicitly;
no history is thinned, silently truncated, or treated as independent. These are
content/expansion limits, not latency/heap guarantees. Blocking inference still
delays the single owning application loop.
One caller owns the reasoner; no worker, scheduler, automatic collection or durable
posterior cache. Ordinary research retention/caller-copy duties remain.

Checks exercise analytic posteriors, covariance normalizers/shared dependence,
ambiguous prefixes, wrong-then-corrected interpretations, all three-record delivery
permutations, observation-time motion, journal restart, reference mismatch and actual
HTTP observation→proposal→leased selection→solver recovery. The capacity checks
compare against independently assembled dense Gaussian likelihoods across two
frames, anisotropic/shared and rank-deficient covariances, motion and batch edges;
10,000-point analytic cases retain shared-uncertainty floors. The real application
retains164 points across partial delivery, revised labels, authority outage and
restart, with identical eventual inference after reverse arrival. Both orders yield the
same final posterior/alignment while every prefix produces a result. The live
collector, richer lab conditions, model calibration and continuous VR UI integration
remain application work; no wearer or physical accuracy claim follows.

## Continuous application

[Scene application](../scene_app/README.md) now connects this independent profile to
explicit durable ingress, original-evidence reconstruction, revisable claims, leased
selection and continuous desktop/WebXR state. Owned measurements can inform the
posterior before delivery; only actual addressed observations form downstream claims.
No Nestbox estimate enters inference. The conservative `SiteRuntime` and old gate
journal observer remain separate profiles. The explicit point model's capacity and
uncertainty/time assumptions remain; no live scene is guessed.

`PointSceneModel.conditioned_frames(posterior, condition_id)` exposes conditional
translation moments for spatial inspection of one declared condition. It uses the
same original evidence and joint shared-error model, retaining the original prior
for an unobserved frame. It neither averages discrete modes nor asks Nestbox for a
pose. The [continuous spatial workspace](../scene_app/README.md#spatial-workspace)
uses these moments to display features and declared geometry alongside immutable
native-frame observations. Inspecting an alternative has no inference/write effect.
