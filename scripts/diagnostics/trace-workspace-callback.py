from pathlib import Path
src = Path(__file__).with_name("trace-vsm-resource.py")
helper = src.read_text().split('\npatch_bundle(\n',1)[0]
helper = helper.replace('before, trace):', 'before, trace, *more):')
helper = helper.replace(
    'code.write_text(text.replace(before, trace + before))',
    '''for marker, addition in more:
            if text.count(marker) != 1:
                raise SystemExit(f"Cannot locate extra hook in {resource_path}")
            text = text.replace(marker, addition + marker)
        code.write_text(text.replace(before, trace + before))''')
exec(helper)
version = "7.5.1.202610291511"
common = "org.eclipse.sirius.common"
core = "org.eclipse.sirius"
patch_bundle(common, version,
    "org/eclipse/sirius/common/tools/internal/resource/EditingSessionWorkspaceListener.java",
    "                        resourceSyncClientNotifier.run(new NullProgressMonitor());\n",
    """                        org.eclipse.core.runtime.jobs.Job delivery = org.eclipse.core.runtime.jobs.Job.getJobManager().currentJob();
                        for (ResourceStatusChange change : changes) {
                            if (!Boolean.getBoolean("capella.workspace.diagnostics")) {
                                continue;
                            }
                            System.err.println("WS_TRACE " + System.nanoTime() + " DELIVER resource="
                                    + System.identityHashCode(change.getResource()) + " uri=" + change.getResource().getURI()
                                    + " old=" + change.getOldStatus() + " new=" + change.getNewStatus()
                                    + " event=" + event.getType() + " listener=" + System.identityHashCode(this)
                                    + " thread=" + Thread.currentThread().getName()
                                    + " deliveryJob=" + (delivery == null ? "-" : delivery.getClass().getName()));
                        }
""")
# Replace the expression exactly once: recording the filter must not consume
# the marker a second time.
bundle = plugins / f"{common}.source_{version}.jar"
source_file = "org/eclipse/sirius/common/tools/api/resource/ResourceSetSync.java"
with zipfile.ZipFile(bundle) as z:
    original = z.read(source_file).decode()
before = "            if (!itsAChangeWeReExpectingFromOurSave(changeFromWorkspace.getResource(), changeFromWorkspace.getNewStatus())) {\n"
assert original.count(before) == 1
# Hook directly before the condition and record membership without removing.
patch_bundle(common, version, source_file, before,
    """            Resource resource = changeFromWorkspace.getResource();
            if (Boolean.getBoolean("capella.workspace.diagnostics")) {
                ResourceStatus status = changeFromWorkspace.getNewStatus();
                boolean expectsSave = (status == ResourceStatus.EXTERNAL_CHANGED
                        || status == ResourceStatus.CONFLICTING_CHANGED || status == ResourceStatus.SYNC)
                        && savedResources.contains(resource);
                System.err.println("WS_TRACE " + System.nanoTime() + " FILTER resource="
                    + System.identityHashCode(resource) + " uri=" + resource.getURI()
                    + " new=" + status + " expectedBeforeFilter=" + expectsSave
                    + " thread=" + Thread.currentThread().getName());
            }
""")
patch_bundle(core, version,
    "org/eclipse/sirius/business/internal/session/danalysis/SessionResourcesSynchronizer.java",
    "            Multimap<ResourceStatus, Resource> newStatuses = getImpactingNewStatuses(changes);\n",
    """            for (ResourceStatusChange change : changes) {
                if (!Boolean.getBoolean("capella.workspace.diagnostics")) {
                    continue;
                }
                System.err.println("WS_TRACE " + System.nanoTime() + " ADMITTED resource="
                        + System.identityHashCode(change.getResource()) + " uri=" + change.getResource().getURI()
                        + " new=" + change.getNewStatus() + " session=" + session.getID()
                        + " identity=" + System.identityHashCode(session) + " thread=" + Thread.currentThread().getName());
            }
""", (
    "        switch (action) {\n",
    """        if (Boolean.getBoolean("capella.workspace.diagnostics")) {
            System.err.println("WS_TRACE " + System.nanoTime() + " ACTION resource="
                + System.identityHashCode(resource) + " uri=" + resource.getURI()
                + " action=" + action + " session=" + session.getID() + " open=" + session.isOpen()
                + " identity=" + System.identityHashCode(session) + " thread=" + Thread.currentThread().getName());
        }
"""))
