from pathlib import Path
import hashlib, subprocess, sys, tempfile, zipfile
base=Path(sys.argv[2]).resolve()
root=Path(sys.argv[1]).resolve()
plugins=root/'plugins'
(ecj,)=plugins.glob('org.eclipse.jdt.core.compiler.batch_*.jar')
java=root/'jre/bin/java'
def modify(text,before,after):
    if text.count(before)!=1: raise RuntimeError(f'not unique: {before}')
    return text.replace(before,after)
def patch(source,text,plugin):
    (jar,)=plugins.glob(plugin+'_*.jar')
    with tempfile.TemporaryDirectory() as td0:
        td=Path(td0); j=td/source.name; j.write_text(text); out=td/'classes'
        args=td/'args'; cp=':'.join(str(p) for p in sorted(plugins.glob('*.jar')))
        args.write_text(f'-nowarn -21 -proc:none\n-cp "{cp}"\n-d "{out}"\n"{j}"\n')
        subprocess.run([java,'-jar',ecj,f'@{args}'],check=True)
        classes={p.relative_to(out).as_posix():p for p in out.rglob('*.class')}
        if not any(n.endswith('/'+source.stem+'.class') for n in classes): raise RuntimeError(source)
        tmp=jar.with_suffix('.tmp')
        with zipfile.ZipFile(jar) as old, zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as new:
            for info in old.infolist():
                if info.filename not in classes: new.writestr(info,old.read(info))
            for name,p in classes.items(): new.write(p,name)
        tmp.replace(jar)
        print(f'{jar}: {len(classes)} classes',flush=True)

source=next(base.rglob('SemanticEditingDomainFactory.java')); text=source.read_text()
anchor='        public void registerAdapters() {'
text=modify(text,anchor,'''        @Override
        public void eNotify(org.eclipse.emf.common.notify.Notification notification) {
            if (Boolean.getBoolean("capella.resource.trace")
                    && notification.getFeatureID(ResourceSet.class) == ResourceSet.RESOURCE_SET__RESOURCES) {
                int type = notification.getEventType();
                if (type >= 3 && type <= 6) {
                    traceResourceChange(type, notification.getOldValue());
                    traceResourceChange(type, notification.getNewValue());
                }
            }
            super.eNotify(notification);
        }

        private void traceResourceChange(int type, Object value) {
            if (value instanceof java.util.Collection<?> values) {
                for (Object entry : values) {
                    traceResourceChange(type, entry);
                }
            } else if (value instanceof Resource resource) {
                URI uri = resource.getURI();
                if (uri != null && uri.toString().contains("com2ass-NAVnone_b2a_first-ABSnone")) {
                    new Throwable("CAPELLA_RS_TRACE " + System.nanoTime() + " MUTATE type=" + type
                            + " set=" + System.identityHashCode(this)
                            + " resource=" + System.identityHashCode(resource) + " uri=" + uri
                            + " thread=" + Thread.currentThread().getName()).printStackTrace(System.err);
                }
            }
        }

'''+anchor)
patch(source,text,'org.polarsys.capella.common.platform.sirius.ted')

source=next(base.rglob('AbstractCapellaProvider.java'));text=source.read_text()
anchor='      if (isHandled(resource.getURI()) && !CapellaResourceHelper.isCapellaFragment(resource.getURI())) {'
text=modify(text,anchor,'''      if (resource == null && Boolean.getBoolean("capella.resource.trace")) {
        new Throwable("CAPELLA_RS_TRACE " + System.nanoTime() + " PROVIDER_NULL set="
            + System.identityHashCode(domain.getResourceSet()) + " thread="
            + Thread.currentThread().getName()).printStackTrace(System.err);
      }
'''+anchor)
patch(source,text,'org.polarsys.capella.core.libraries')

source=base / 'artifacts' / 'ResourceDeltaVisitor.java'
assert hashlib.sha256(source.read_bytes()).hexdigest() == 'e9ee6e2f70568c8c2fba0977d0e711b0320429b4b8511c2948f5e0733ae90f36'
text=source.read_text()
anchor='            for (Resource resource : initialresources) {'
text=modify(text,anchor,anchor+'''
                if (resource == null && Boolean.getBoolean("capella.resource.trace")) {
                    new Throwable("CAPELLA_RS_TRACE " + System.nanoTime() + " VISITOR_NULL set="
                            + System.identityHashCode(workspaceBackend.getObservedSet())
                            + " deltaURI=" + uri + " thread="
                            + Thread.currentThread().getName()).printStackTrace(System.err);
                }''')
patch(source,text,'org.eclipse.sirius.common')

source = next(base.rglob('RelationStability.java'))
text = source.read_text()
text = modify(text, '    MigrationHelper.migrateProject(project);', '''    boolean traceGeometry = java.util.Set.of(
        "ass2ass-NAVb2a-ABSboth",
        "ass2ass-NAVnone_a2b_first-ABSa2b",
        "com2ass-NAVnone_b2a_first-ABSnone").contains(project.getName());
    if (traceGeometry) {
      tracePersistedGeometry("before-migration");
    }
    MigrationHelper.migrateProject(project);
    if (traceGeometry) {
      tracePersistedGeometry("after-migration-before-open");
    }''')
text = modify(text, '    assertAssociationModel(uiState);', '''    if (traceGeometry) {
      tracePersistedGeometry("after-open");
      var part = DiagramServices.getDiagramServices().getEditPart(uiState.association());
      if (part != null && part.getModel() instanceof org.eclipse.gmf.runtime.notation.Edge edge) {
        var bendpoints = edge.getBendpoints();
        var serialized = bendpoints instanceof org.eclipse.gmf.runtime.notation.RelativeBendpoints relative
            ? relative.getPoints() : bendpoints;
        System.err.println("CAPELLA_GEOMETRY " + project.getName() + " memory " + serialized
            + " figure " + uiState.bendPoints());
      } else {
        System.err.println("CAPELLA_GEOMETRY " + project.getName() + " no GMF edge");
      }
    }
    assertAssociationModel(uiState);''')
text = modify(text, '  @Test\n  @Override\n  public void test() throws Exception {', '''  private void tracePersistedGeometry(String phase) {
    var file = project.getFile("RelationStabilityCDB.aird");
    try {
      // The fixture is a known local AIRD with one notation edge. Read only the
      // serialized points, without opening a second EMF Resource or a session.
      String aird = java.nio.file.Files.readString(file.getLocation().toFile().toPath());
      var pattern = java.util.regex.Pattern.compile("<bendpoints\\\\b[^>]*?\\\\bpoints=\\\\x22([^\\\\x22]*)\\\\x22");
      var matches = pattern.matcher(aird);
      if (matches.find()) {
        System.err.println("CAPELLA_GEOMETRY " + project.getName() + " disk " + phase + " " + matches.group(1));
      } else {
        System.err.println("CAPELLA_GEOMETRY " + project.getName() + " disk " + phase + " no serialized bendpoints");
      }
    } catch (Exception e) {
      System.err.println("CAPELLA_GEOMETRY_ERROR " + project.getName() + " " + phase + ": " + e);
    }
  }

  @Test
  @Override
  public void test() throws Exception {''')
patch(source, text, 'org.polarsys.capella.test.migration.ju')
