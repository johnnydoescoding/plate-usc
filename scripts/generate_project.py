"""Recreate the dependency-free Xcode project. Run from any directory."""
from pathlib import Path
import hashlib
import plistlib
root = Path(__file__).resolve().parents[1]
ios = root / 'ios'
def uid(name): return hashlib.sha1(name.encode()).hexdigest()[:24].upper()
objects = []
def obj(name, value): objects.append(f'{uid(name)} = {{ {value} }};'); return uid(name)
files = ['Models.swift', 'Store.swift', 'PlateApp.swift']
resources = ['Logos/evk.png', 'Logos/parkside.png', 'Logos/university-village.png']
for f in resources:
 obj(f, f'isa = PBXFileReference; lastKnownFileType = image.png; path = "{f}"; sourceTree = "<group>";')
 obj('build'+f, f'isa = PBXBuildFile; fileRef = {uid(f)};')
for f in files:
 obj(f, f'isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = {f}; sourceTree = "<group>";')
 obj('build'+f, f'isa = PBXBuildFile; fileRef = {uid(f)};')
obj('product', 'isa = PBXFileReference; explicitFileType = wrapper.application; path = Plate.app; sourceTree = BUILT_PRODUCTS_DIR;')
obj('sources', 'isa = PBXSourcesBuildPhase; buildActionMask = 2147483647; files = (' + ','.join(uid('build'+f) for f in files) + '); runOnlyForDeploymentPostprocessing = 0;')
obj('frameworks', 'isa = PBXFrameworksBuildPhase; buildActionMask = 2147483647; files = (); runOnlyForDeploymentPostprocessing = 0;')
obj('resources', 'isa = PBXResourcesBuildPhase; buildActionMask = 2147483647; files = (' + ','.join(uid('build'+f) for f in resources) + '); runOnlyForDeploymentPostprocessing = 0;')
obj('appgroup', 'isa = PBXGroup; path = Plate; sourceTree = "<group>"; children = (' + ','.join(uid(f) for f in files + resources) + ');')
obj('products', f'isa = PBXGroup; name = Products; sourceTree = "<group>"; children = ({uid("product")});')
obj('main', f'isa = PBXGroup; sourceTree = "<group>"; children = ({uid("appgroup")},{uid("products")});')
for mode in ['Debug','Release']:
 common = 'SDKROOT = iphoneos; IPHONEOS_DEPLOYMENT_TARGET = 17.0; SWIFT_VERSION = 5.0; CLANG_ENABLE_MODULES = YES;'
 obj('project'+mode, f'isa = XCBuildConfiguration; name = {mode}; buildSettings = {{ {common} }};')
 opt = '-Onone' if mode == 'Debug' else '-O'
 obj('target'+mode, f'''isa = XCBuildConfiguration; name = {mode}; buildSettings = {{
 {common} PRODUCT_BUNDLE_IDENTIFIER = com.johnnydoescoding.Plate; PRODUCT_NAME = "$(TARGET_NAME)";
 CODE_SIGN_STYLE = Automatic; GENERATE_INFOPLIST_FILE = NO; INFOPLIST_FILE = "Plate/Info-{mode}.plist";
 TARGETED_DEVICE_FAMILY = "1,2"; SUPPORTED_PLATFORMS = "iphoneos iphonesimulator";
 MARKETING_VERSION = 0.1.0; CURRENT_PROJECT_VERSION = 1; SWIFT_OPTIMIZATION_LEVEL = "{opt}";
 ENABLE_PREVIEWS = YES; SWIFT_EMIT_LOC_STRINGS = YES; }};''')
for kind in ['project','target']:
 obj(kind+'configs', f'isa = XCConfigurationList; buildConfigurations = ({uid(kind+"Debug")},{uid(kind+"Release")}); defaultConfigurationIsVisible = 0; defaultConfigurationName = Release;')
obj('target', f'''isa = PBXNativeTarget; buildConfigurationList = {uid('targetconfigs')};
 buildPhases = ({uid('sources')},{uid('frameworks')},{uid('resources')}); buildRules = (); dependencies = ();
 name = Plate; productName = Plate; productReference = {uid('product')}; productType = "com.apple.product-type.application";''')
obj('project', f'''isa = PBXProject; attributes = {{ BuildIndependentTargetsInParallel = YES; LastUpgradeCheck = 2600; }};
 buildConfigurationList = {uid('projectconfigs')}; compatibilityVersion = "Xcode 14.0"; developmentRegion = en;
 knownRegions = (en,Base); mainGroup = {uid('main')}; productRefGroup = {uid('products')};
 projectDirPath = ""; projectRoot = ""; targets = ({uid('target')});''')
(ios/'Plate.xcodeproj/project.pbxproj').write_text('// !$*UTF8*$!\n{ archiveVersion = 1; classes = {}; objectVersion = 56; objects = {\n'+'\n'.join(objects)+f'\n}}; rootObject = {uid("project")}; }}\n')
for mode in ['Debug','Release']:
 info = {'CFBundleDisplayName':'Plate','CFBundleExecutable':'$(EXECUTABLE_NAME)','CFBundleIdentifier':'$(PRODUCT_BUNDLE_IDENTIFIER)',
 'CFBundleInfoDictionaryVersion':'6.0','CFBundleName':'$(PRODUCT_NAME)','CFBundlePackageType':'APPL','CFBundleShortVersionString':'$(MARKETING_VERSION)',
 'CFBundleVersion':'$(CURRENT_PROJECT_VERSION)','LSRequiresIPhoneOS':True,'UILaunchScreen':{},
 'UIApplicationSceneManifest':{'UIApplicationSupportsMultipleScenes':False},
 'UISupportedInterfaceOrientations':['UIInterfaceOrientationPortrait','UIInterfaceOrientationLandscapeLeft','UIInterfaceOrientationLandscapeRight'],
 'NSLocalNetworkUsageDescription':'Plate connects to your development backend on your Mac to fetch menus and predictions.',
 'NSAppTransportSecurity': {'NSAllowsLocalNetworking': True, 'NSAllowsArbitraryLoads': mode == 'Debug'}}
 (ios/f'Plate/Info-{mode}.plist').write_bytes(plistlib.dumps(info))
schemes = ios/'Plate.xcodeproj/xcshareddata/xcschemes'; schemes.mkdir(parents=True,exist_ok=True)
ref = f'<BuildableReference BuildableIdentifier="primary" BlueprintIdentifier="{uid("target")}" BuildableName="Plate.app" BlueprintName="Plate" ReferencedContainer="container:Plate.xcodeproj"/>'
(schemes/'Plate.xcscheme').write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<Scheme LastUpgradeVersion="2600" version="1.3"><BuildAction parallelizeBuildables="YES" buildImplicitDependencies="YES"><BuildActionEntries><BuildActionEntry buildForTesting="YES" buildForRunning="YES" buildForProfiling="YES" buildForArchiving="YES" buildForAnalyzing="YES">{ref}</BuildActionEntry></BuildActionEntries></BuildAction><TestAction buildConfiguration="Debug"/><LaunchAction buildConfiguration="Debug" selectedDebuggerIdentifier="Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier="Xcode.IDEFoundation.Launcher.LLDB" launchStyle="0" useCustomWorkingDirectory="NO" ignoresPersistentStateOnLaunch="NO" debugDocumentVersioning="YES" allowLocationSimulation="YES"><BuildableProductRunnable runnableDebuggingMode="0">{ref}</BuildableProductRunnable></LaunchAction><ProfileAction buildConfiguration="Release"><BuildableProductRunnable runnableDebuggingMode="0">{ref}</BuildableProductRunnable></ProfileAction><AnalyzeAction buildConfiguration="Debug"/><ArchiveAction buildConfiguration="Release" revealArchiveInOrganizer="YES"/></Scheme>''')
print('Generated ios/Plate.xcodeproj')
