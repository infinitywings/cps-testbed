// Plant PLC (phase C1): same pinned compiler call as compile_native_plc.mjs, for plc/plant/PlantControl.st.
// Use the official STruC++ public API: its 0.7 CLI omits debugTableCpp,
// which OpenPLC v4 needs even when symbolic debugging is not requested.
import {compile} from '../external/strucpp/dist/index.js';
import {discoverStlibs} from '../external/strucpp/dist/node/library-loader.js';
import {readFileSync, writeFileSync, mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const compiler = resolve(root, 'external/strucpp');
const revision = execFileSync('git', ['-C', compiler, 'rev-parse', 'HEAD'], {encoding: 'utf8'}).trim();
if (revision !== 'fcccfbdf53704fad1f5e71dd2a05d440b9028b47') throw new Error('Compiler pin mismatch');
if (execFileSync('git', ['-C', compiler, 'diff', '--name-only'], {encoding: 'utf8'}).trim()) throw new Error('Compiler source modified');
const sourcePath = resolve(root, process.argv[3] || 'plc/plant', 'PlantControl.st');  // C2: plc/plant_c2
const bytes = readFileSync(sourcePath), source = bytes.toString('utf8');
const md5 = createHash('md5').update(bytes).digest('hex');
const result = compile(source, {fileName: 'PlantControl.st', headerFileName: 'generated.hpp',
  libraries: discoverStlibs(resolve(compiler, 'libs')), sourceComments: true, md5});
if (!result.success || !result.debugTableCpp || !result.debugMap) throw new Error(JSON.stringify(result.errors));
const output = resolve(process.argv[2]);
mkdirSync(output, {recursive: true});
writeFileSync(resolve(output, 'generated.cpp'), result.cppCode);
writeFileSync(resolve(output, 'generated.hpp'), result.headerCode);
writeFileSync(resolve(output, 'generated_debug.cpp'), result.debugTableCpp);
writeFileSync(resolve(output, 'debug-map.json'), JSON.stringify(result.debugMap, null, 2));
writeFileSync(resolve(output, 'defines.h'), `#define PROGRAM_MD5 "${md5}"\n`);
writeFileSync(resolve(output, 'compile_receipt.json'), JSON.stringify({compiler_revision: revision,
  source_sha256: createHash('sha256').update(bytes).digest('hex'), node: process.version,
  warnings: result.warnings, method: 'unmodified official public API, including debugger pointer table'}, null, 2));
console.log(JSON.stringify({compiled: output, compiler_revision: revision}));
