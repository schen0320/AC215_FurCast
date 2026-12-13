// Run with the project's Node 22.22+; no Firebase/GCP credentials or npm dependencies needed.
import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
registerHooks({resolve(specifier, context, next) {
  return specifier.startsWith("@/") ? {url: new URL("../src/" + specifier.slice(2) + ".ts", import.meta.url).href, shortCircuit:true} : next(specifier, context);
}});
const { bioFacts, templateBio, descriptionOrigin, publicationOrigin, descriptionSnapshot, isGeneratedDescription } = await import("../src/lib/descriptionDraft.ts");
const { createInitialState, intakeReducer } = await import("../src/lib/intakeReducer.ts");
const { buildIntakeSubmission } = await import("../src/lib/modelFeedback.ts");
const { animalToDraft, draftToAnimalUpdate } = await import("../src/lib/editAnimal.ts");
function state() {
  let s = createInitialState();
  s = intakeReducer(s,{type:"intake/set",intakeId:"draft-1"});
  return intakeReducer(s,{type:"profile/update",patch:{name:"Buddy", specialNeeds:"private",behaviorNotes:"internal",goodWithKids:"unknown"}});
}
const generated = {description:"Meet Buddy!",source:"llm",descriptionProof:"proof-for-buddy"};
test("send the staff-entered profile facts only, never intake dates or type; fallback is labeled", () => {
  const s = state().draft; const input = {...s,ageGroup:null};
  assert.deepEqual(Object.keys(bioFacts(input)).sort(),["ageGroup","attributes","profile"]);
  assert.deepEqual(Object.keys(bioFacts(input).profile).sort(),
    ["behaviorNotes","goodWithCats","goodWithDogs","goodWithKids","name","sexAtIntake","spayedNeutered","specialNeeds","vaccination"]);
  assert.equal(bioFacts(input).profile.behaviorNotes,"internal");
  assert.deepEqual(templateBio(input),{description:"Meet Buddy!",source:"template"});
});
test("late AI responses cannot overwrite staff text or generate from obsolete form values", () => {
  const s = state(); const action = {type:"description/generated", result:generated,snapshot:descriptionSnapshot(s.draft),openNext:true};
  for (const edit of [{type:"description/set",text:"My text"},{type:"profile/update",patch:{name:"Rex"}},{type:"attributes/update",patch:{colorAtIntake:"black"}}]) {
    const changed = intakeReducer(s,edit); assert.strictEqual(intakeReducer(changed,action),changed);
  }
});
test("publish uses the exact generated text and proof, manual edits lose AI attribution, revert restores it", () => {
  const s = state(); const done = intakeReducer(s,{type:"description/generated",result:generated,snapshot:descriptionSnapshot(s.draft),openNext:true});
  assert.equal(done.draft.completedStep,3);assert.ok(done.expandedSteps.includes(4));
  const f = buildIntakeSubmission(done.draft).final;
  assert.deepEqual([f.description,f.descriptionSource,f.descriptionProof],["Meet Buddy!","llm","proof-for-buddy"]);
  const edit = intakeReducer(done,{type:"description/set",text:"Meet Buddy! "});
  assert.deepEqual(publicationOrigin(edit.draft),{descriptionSource:"staff"});
  const revert = intakeReducer(edit,{type:"description/set",text:done.draft.templateDescription});
  assert.equal(publicationOrigin(revert.draft).descriptionProof,"proof-for-buddy");
});
test("accept legacy saved templates; an invalid AI response never earns an AI label", () => {
  assert.equal(descriptionOrigin({templateDescription:"Old text",description:"Old text"}),"template");
  assert.equal(descriptionOrigin({templateDescription:null,description:"My text"}),"staff");
  assert.ok(isGeneratedDescription(generated)); assert.equal(isGeneratedDescription({description:"Hi",source:"llm"}),false);
  assert.equal(isGeneratedDescription({description:"  ",source:"template"}),false);
});
test("editing a published AI bio preserves unchanged provenance; new exact draft is attested, staff edit isn't", () => {
  const a={id:"a",name:"Buddy",intakeDate:"2026-09-15",predictionInput:{species:"Dog",ageDaysApprox:null,sexAtIntake:null,intakeType:null,intakeCondition:null,breedAtIntake:null,colorAtIntake:null},profile:{},predictions:{breed:{}},coverPhotoId:null,photos:[],isMixed:false,description:{text:"Old AI",sourceInfo:{source:"llm"}}};
  const d=animalToDraft(a);
  assert.equal(descriptionOrigin(d),"llm");assert.deepEqual(draftToAnimalUpdate(a,d,d),{});
  const next={...d,description:generated.description,templateDescription:generated.description,generatedDescriptionSource:"llm",descriptionProof:"proof-for-buddy"};
  assert.deepEqual(draftToAnimalUpdate(a,d,next).description,{text:generated.description,source:"llm",descriptionProof:generated.descriptionProof});
  assert.deepEqual(draftToAnimalUpdate(a,d,{...next,description:"Staff bio"}).description,{text:"Staff bio",source:"staff"});
});
