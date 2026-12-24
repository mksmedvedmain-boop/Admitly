const fs=require('fs'),s=fs.readFileSync('frontend/app.js','utf8');
let src=fs.readFileSync('frontend/unidata.js','utf8');
for(let k of ['TEST_RANGES','ACADEMIC_TESTS','DIRS','COUNTRY_TEACH_LANG','MAJOR_CATEGORIES']){
 let a=s.indexOf('const '+k+' =');src+='\n'+s.slice(a,s.indexOf(';',a)+1);
}
for(let k of 'findMajorCategory uniData userDirs programStrength costInfo academicStrength egeReality admissionReality toSATEquivalent matchParts matchWeightsFor computeMatch'.split(' ')){
 let a=s.indexOf('function '+k+'(');if(a<0) throw Error(k);src+='\n'+s.slice(a,s.indexOf('\n}',a)+2);
}
const [universities,match,cost,reality]=new Function(src+';return [UNIVERSITIES,computeMatch,costInfo,admissionReality]')();
const profiles=JSON.parse(fs.readFileSync(0,'utf8'));
const rows=universities.flatMap(u=>profiles.map(([budget,gpa,key,score,needsAid,country])=>{
 const p={budget,gpa,needsAid,homeCountry:country||u.country,tests:key?{[key]:{taken:true,score}}:{},major:'Computer Science',majors:[],nativeLang:'en',research:3,climate:[],setting:[],size:[],degreeLevel:'bachelor'};
 const c=cost(u,p);
 return [u.id,match(u,p),c.total,c.gap,c.aidMax,c.verdict,reality(u,p),c.aid];
}));
process.stdout.write(JSON.stringify(rows));
