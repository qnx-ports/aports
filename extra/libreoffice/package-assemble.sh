#!/system/bin/bash
# Assemble a registered, runnable LibreOffice instdir from the aport build products.
#
# Generates the UNO registries by AGGREGATING the build-produced .component files
# (writerperfect-free by construction -- writerperfect is never built), so
# registration is build-driven and deterministic without a top-level make (which
# would hit the postprocess Rdb wall and the REVENGE build-type wall):
#   * services.rdb          <- the URE runtime components (12 known libs)
#   * services/office.rdb   <- every other (office) component
# Copies the prebuilt UNO type rdbs, templates the bootstrap rc files, and
# VALIDATES (well-formed, dup-free, every referenced .so present) before install.
# Idempotent: rebuilds the registries from scratch each run; backs up any existing.
set -u
R=${1:-/data/home/qnxuser/rel/libreoffice-25.8.7.3}
P=$R/instdir/program
CT=$R/workdir/ComponentTarget
UA=$R/workdir/UnoApiTarget
TS=$(date -u +%Y%m%dT%H%M%SZ)

# The 12 URE runtime components -> services.rdb (everything else -> office.rdb).
URE_LIBS="libbinaryurplo libbootstraplo libintrospectionlo libinvocadaptlo libinvocationlo libiolo libnamingservicelo libproxyfaclo libreflectionlo libstocserviceslo libuuresolverlo libunordflo"

inner(){ tr -d '\n' < "$1" | sed -e 's/<?xml[^>]*>//' -e 's/<components[^>]*>//' -e 's#</components>##'; }
# a .component's referenced lib; office comps use $LO_LIB_DIR, URE comps $URE_INTERNAL_LIB_DIR.
libof(){ grep -oE '\$(LO_LIB_DIR|URE_INTERNAL_LIB_DIR)/[a-zA-Z0-9_]+\.so' "$1" | head -1 | sed -E 's#\$(LO_LIB_DIR|URE_INTERNAL_LIB_DIR)/##;s#\.so##'; }
comps(){ grep -o '<component ' "$1" | wc -l; }
impls(){ grep -o '<implementation ' "$1" | wc -l; }
dups(){ grep -oE 'implementation name="[^"]*"' "$1" | sort | uniq -d | wc -l; }

[ -d "$CT" ] || { echo "ERR no ComponentTarget dir ($CT) -- build phase must run first"; exit 2; }
mkdir -p "$P/services" "$P/types"

echo "=== registry aggregation ==="
URE_INS=""; OFF_INS=""; nUR=0; nOF=0
for f in $(find "$CT" -name '*.component' 2>/dev/null | sort); do
  lib=$(libof "$f"); [ -n "$lib" ] || continue
  case " $URE_LIBS " in
    *" $lib "*) URE_INS="$URE_INS$(inner "$f")"; nUR=$((nUR+1));;
    *)          OFF_INS="$OFF_INS$(inner "$f")"; nOF=$((nOF+1));;
  esac
done
echo "aggregated: office components=$nOF  URE components=$nUR"

HDR='<?xml version="1.0"?><components xmlns="http://openoffice.org/2010/uno-components">'
{ printf '%s' "$HDR"; printf '%s' "$URE_INS"; printf '</components>'; } > "$P/services.rdb.new"
{ printf '%s' "$HDR"; printf '%s' "$OFF_INS"; printf '</components>'; } > "$P/services/office.rdb.new"

echo "=== type rdbs (built as app-lib prerequisites) ==="
for m in "udkapi.rdb:$P/types.rdb" "offapi.rdb:$P/types/offapi.rdb" "oovbaapi.rdb:$P/types/oovbaapi.rdb"; do
  s=$UA/${m%%:*}; d=${m##*:}
  [ -f "$s" ] || { echo "ERR missing type rdb $s"; exit 3; }
  cp "$s" "$d"; echo "  $(basename "$s") -> ${d#$P/} ($(wc -c <"$d") bytes)"
done

echo "=== validate registries ==="
fail=0
for pair in "$P/services.rdb.new:URE" "$P/services/office.rdb.new:office"; do
  rdb=${pair%%:*}; tag=${pair##*:}
  wf=$(python3 -c "import xml.etree.ElementTree as ET; ET.parse('$rdb'); print('yes')" 2>/dev/null || echo no)
  nc=$(comps "$rdb"); ni=$(impls "$rdb"); nd=$(dups "$rdb")
  echo "  $tag: components=$nc impls=$ni dup_impls=$nd well_formed=$wf"
  [ "$wf" = yes ] || { echo "  FAIL $tag not well-formed"; fail=1; }
  [ "$nd" = 0 ]   || { echo "  FAIL $tag has duplicate implementations"; fail=1; }
done

echo "=== referenced .so presence ==="
miss=0
for rdb in "$P/services.rdb.new" "$P/services/office.rdb.new"; do
  for so in $(grep -oE '\$(LO_LIB_DIR|URE_INTERNAL_LIB_DIR)/[a-zA-Z0-9_]+\.so' "$rdb" | sed -E 's#\$(LO_LIB_DIR|URE_INTERNAL_LIB_DIR)/##' | sort -u); do
    [ -f "$P/$so" ] || { echo "  MISSING .so referenced by a component: $so"; miss=$((miss+1)); }
  done
done
echo "  missing referenced .so: $miss"
[ "$miss" = 0 ] || fail=1

if [ "$fail" != 0 ]; then
  echo "ASSEMBLE_RESULT: FAIL -- registries NOT installed (.new kept for inspection)"
  exit 4
fi

# install (backup any existing first)
for f in services.rdb services/office.rdb; do
  [ -f "$P/$f" ] && cp "$P/$f" "$P/$f.bak-$TS"
  mv "$P/$f.new" "$P/$f"
done
echo "installed: services.rdb ($(comps "$P/services.rdb") comp) office.rdb ($(comps "$P/services/office.rdb") comp)"

echo "=== bootstrap rc files (templated, path-portable) ==="
cat > "$P/fundamentalrc" <<'RC'
[Bootstrap]
BRAND_BASE_DIR=${ORIGIN}/..
BRAND_INI_DIR=${ORIGIN}
BRAND_SHARE_SUBDIR=share
BRAND_SHARE_RESOURCE_SUBDIR=program/resource
CONFIGURATION_LAYERS=xcsxcu:${BRAND_BASE_DIR}/share/registry res:${BRAND_BASE_DIR}/share/registry bundledext:${${BRAND_BASE_DIR}/program/lounorc:BUNDLED_EXTENSIONS_USER}/registry/com.sun.star.comp.deployment.configuration.PackageRegistryBackend/configmgr.ini sharedext:${${BRAND_BASE_DIR}/program/lounorc:SHARED_EXTENSIONS_USER}/registry/com.sun.star.comp.deployment.configuration.PackageRegistryBackend/configmgr.ini userext:${${BRAND_BASE_DIR}/program/lounorc:UNO_USER_PACKAGES_CACHE}/registry/com.sun.star.comp.deployment.configuration.PackageRegistryBackend/configmgr.ini user:!${$BRAND_BASE_DIR/program/bootstraprc:UserInstallation}/user/registrymodifications.xcu
LO_LIB_DIR=${BRAND_BASE_DIR}/program
BAK_EXTENSIONS=${$ORIGIN/lounorc:TMP_EXTENSIONS}
BUNDLED_EXTENSIONS=${$ORIGIN/lounorc:BUNDLED_EXTENSIONS}
BUNDLED_EXTENSIONS_USER=${$ORIGIN/lounorc:BUNDLED_EXTENSIONS_USER}
SHARED_EXTENSIONS_USER=${$ORIGIN/lounorc:SHARED_EXTENSIONS_USER}
UNO_SHARED_PACKAGES_CACHE=${$ORIGIN/lounorc:UNO_SHARED_PACKAGES_CACHE}
TMP_EXTENSIONS=${$ORIGIN/lounorc:TMP_EXTENSIONS}
UNO_USER_PACKAGES_CACHE=${$ORIGIN/lounorc:UNO_USER_PACKAGES_CACHE}
URE_BIN_DIR=${BRAND_BASE_DIR}/program
URE_MORE_SERVICES=${${$ORIGIN/lounorc:PKG_UserUnoFile}:UNO_SERVICES} ${${$ORIGIN/lounorc:PKG_SharedUnoFile}:UNO_SERVICES} ${${$ORIGIN/lounorc:PKG_BundledUnoFile}:UNO_SERVICES} <$ORIGIN/services>*
URE_MORE_TYPES=<$ORIGIN/types>* ${${$ORIGIN/lounorc:PKG_UserUnoFile}:UNO_TYPES} ${${$ORIGIN/lounorc:PKG_SharedUnoFile}:UNO_TYPES} ${${$ORIGIN/lounorc:PKG_BundledUnoFile}:UNO_TYPES}
RC
cat > "$P/lounorc" <<'RC'
[Bootstrap]
PKG_BundledUnoFile=$BUNDLED_EXTENSIONS_USER/registry/com.sun.star.comp.deployment.component.PackageRegistryBackend/unorc
PKG_SharedUnoFile=$SHARED_EXTENSIONS_USER/registry/com.sun.star.comp.deployment.component.PackageRegistryBackend/unorc
PKG_UserUnoFile=$UNO_USER_PACKAGES_CACHE/registry/com.sun.star.comp.deployment.component.PackageRegistryBackend/unorc
BAK_EXTENSIONS=${$BRAND_BASE_DIR/program/bootstraprc:UserInstallation}/user/extensions/bak
BUNDLED_EXTENSIONS=$BRAND_BASE_DIR/share/extensions
BUNDLED_EXTENSIONS_USER=${$BRAND_BASE_DIR/program/bootstraprc:UserInstallation}/user/extensions/bundled
TMP_EXTENSIONS=${$BRAND_BASE_DIR/program/bootstraprc:UserInstallation}/user/extensions/tmp
SHARED_EXTENSIONS_USER=${$BRAND_BASE_DIR/program/bootstraprc:UserInstallation}/user/extensions/shared
UNO_SHARED_PACKAGES=$BRAND_BASE_DIR/share/uno_packages
UNO_SHARED_PACKAGES_CACHE=$UNO_SHARED_PACKAGES/cache
UNO_USER_PACKAGES=${$BRAND_BASE_DIR/program/bootstraprc:UserInstallation}/user/uno_packages
UNO_USER_PACKAGES_CACHE=$UNO_USER_PACKAGES/cache
RC
cat > "$P/unorc" <<'RC'
[Bootstrap]
URE_INTERNAL_LIB_DIR=${ORIGIN}
UNO_TYPES=${ORIGIN}/types.rdb ${URE_MORE_TYPES}
UNO_SERVICES=${ORIGIN}/services.rdb ${URE_MORE_SERVICES}
RC
cat > "$P/bootstraprc" <<'RC'
[Bootstrap]
InstallMode=<installmode>
ProductKey=LibreOffice 25.8
UserInstallation=$ORIGIN/../instdir-userprofile
RC
cat > "$P/sofficerc" <<'RC'
[Bootstrap]
HideEula=1
Logo=1
NativeProgress=false
URE_BOOTSTRAP=${ORIGIN}/fundamentalrc
RC
cat > "$P/versionrc" <<'RC'
[Version]
AllLanguages=en-US
buildid=25.8.7.3
ReferenceOOoMajorMinor=4.1
Vendor=QNX
RC
echo "  wrote fundamentalrc lounorc unorc bootstraprc sofficerc versionrc"

echo "ASSEMBLE_RESULT: PASS"
echo "  office.rdb components : $(comps "$P/services/office.rdb")"
echo "  services.rdb components: $(comps "$P/services.rdb")"
echo "  soffice.bin           : $([ -f "$P/soffice.bin" ] && echo present || echo MISSING)"
echo "  program .so count     : $(ls "$P"/*.so 2>/dev/null | wc -l)"
