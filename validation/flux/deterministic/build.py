"""Build test-only clock and batch-boundary extensions in a disposable container.

Run with the unchanged validation volume at /ws0 and a writable /workspace copy.
The normal reference volume and checkout sources are never edited.
"""
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


def replace(path, before, after):
    source = path.read_text()
    if source.count(before) != 1:
        raise RuntimeError(f'Expected one patch location in {path}: {before!r}')
    path.write_text(source.replace(before, after))


destination = Path(sys.argv[1])
destination.mkdir(parents=True, exist_ok=True)
root = Path('/workspace/flux-sched')
files = ['resource/modules/resource_match.cpp',
         'qmanager/modules/qmanager_callbacks.hpp',
         'qmanager/modules/qmanager_callbacks.cpp',
         'qmanager/modules/quiescence.hpp']
for name in files:
    shutil.copyfile(Path('/ws0/flux-sched') / name, root / name)

resource = root / files[0]
resource.write_text('#include <cstdio>\n' + resource.read_text())
replace(resource,
        '    *at = *now = epoch.count ();\n',
        '''    *at = *now = epoch.count ();
    // Validation only: retain the event's second while the virtual clock runs.
    if (FILE *f = fopen ("/tmp/dr_evt_event_time", "r")) {
        long long event = 0;
        const bool valid = fscanf (f, "%lld", &event) == 1;
        fclose (f);
        if (!valid) {
            errno = EINVAL;
            return -1;
        }
        *at = *now = event;
        if (FILE *audit = fopen ("/tmp/dr_evt_clock_audit", "a")) {
            fprintf (audit, "%lld %lld\\n", event,
                     static_cast<long long> (epoch.count ()));
            fclose (audit);
        }
    }
''')

replace(root / files[1], '    bool pls_post_loop{false};\n',
        '''    bool pls_post_loop{false};
    // Test-only state owned by the scheduler context, reset on module unload.
    bool validation_batch_closed{false};
    unsigned long long validation_batches{0};
''')
callbacks = root / files[2]
replace(callbacks,
        '    ctx->pls_post_loop = false;\n',
        '''    ctx->pls_post_loop = false;
    if (ctx->validation_batch_closed)
        return;
''')
replace(callbacks,
        '    if (!ctx->pls_sched_loop && !ctx->pls_post_loop)\n',
        '''    if (ctx->validation_batch_closed)
        return;
    if (!ctx->pls_sched_loop && !ctx->pls_post_loop)
''')

quiescence = root / files[3]
replace(quiescence, '    static void request_cb (', '''    // Begin is explicit: normal Fiction and sched.quiescent retain their behavior.
    static void begin_cb (flux_t *h, flux_msg_handler_t *,
                          const flux_msg_t *msg, void *arg)
    {
        auto *self = static_cast<quiescence_service_t *> (arg);
        if (self->ctx->validation_batch_closed || self->busy ()) {
            flux_respond_error (h, msg, EBUSY, "previous batch not settled");
            return;
        }
        self->ctx->validation_batch_closed = true;
        flux_respond_pack (h, msg, "{s:i}", "validation_version", 1);
    }

    static void state_cb (flux_t *h, flux_msg_handler_t *,
                          const flux_msg_t *msg, void *arg)
    {
        auto *self = static_cast<quiescence_service_t *> (arg);
        flux_respond_pack (h, msg, "{s:i s:b s:I}", "validation_version", 1,
                           "closed", self->ctx->validation_batch_closed,
                           "batches", static_cast<json_int_t> (
                               self->ctx->validation_batches));
    }

    static void request_cb (''')
replace(quiescence,
        '!self->query && !self->busy ()',
        '!self->query && (self->ctx->validation_batch_closed || !self->busy ())')
replace(quiescence,
        '''        if (requests.empty () || query || busy ())
            return;
        if (queried) {''',
        '''        if (requests.empty () || query)
            return;
        if (ctx->validation_batch_closed && queried) {
            size_t pending = 0;
            for (const auto &[name, queue] : ctx->queues)
                pending += queue->quiescence_pending_count ();
            // Fiction's jobtap requests this only after all expected jobs have
            // reached sched/inactive. The job-manager round trip fences free
            // messages and waits for its unheld allocation batch to be admitted.
            if (manager_queued == 0 && manager_pending >= 0
                && pending == static_cast<size_t> (manager_pending)) {
                ctx->validation_batch_closed = false;
                ++ctx->validation_batches;
            }
            queried = false;
        }
        if (!ctx->validation_batch_closed && busy ())
            return;
        if (queried) {''')
replace(quiescence,
        '            {FLUX_MSGTYPE_REQUEST, "sched.quiescent", request_cb, FLUX_ROLE_USER},',
        '''            {FLUX_MSGTYPE_REQUEST, "sched.validation-begin", begin_cb, FLUX_ROLE_USER},
            {FLUX_MSGTYPE_REQUEST, "sched.validation-state", state_cb, FLUX_ROLE_USER},
            {FLUX_MSGTYPE_REQUEST, "sched.quiescent", request_cb, FLUX_ROLE_USER},''')

subprocess.run(['cmake', '--build', '/workspace/flux-sched-build', '--target',
                'sched-fluxion-resource-module', 'sched-fluxion-qmanager', '-j8'],
               check=True)
artifacts = ['resource/modules/libsched-fluxion-resource-module.so',
             'qmanager/modules/sched-fluxion-qmanager.so']
manifest = {'sources': {}, 'artifacts': {}}
patch = []
for name in files:
    manifest['sources'][name] = hashlib.sha256((root / name).read_bytes()).hexdigest()
    patch.extend(difflib.unified_diff(
        (Path('/ws0/flux-sched') / name).read_text().splitlines(keepends=True),
        (root / name).read_text().splitlines(keepends=True),
        fromfile='a/' + name, tofile='b/' + name))
for name in artifacts:
    artifact = Path('/workspace/flux-sched-build') / name
    shutil.copyfile(artifact, destination / artifact.name)
    manifest['artifacts'][artifact.name] = hashlib.sha256(artifact.read_bytes()).hexdigest()
(destination / 'build.json').write_text(json.dumps(manifest, indent=2) + '\n')
(destination / 'source.patch').write_text(''.join(patch))
