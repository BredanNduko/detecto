/**
 * Demo images shipped in public/samples/.
 *
 * `expectedPeople` is the ground-truth person count taken from the source
 * dataset annotations (COCO val2017 `instances_val2017.json`, category
 * "person", iscrowd=0). It is used by the evaluation run and shown in the UI so
 * a reviewer can compare the detector's count against a known number.
 */
export const SAMPLE_IMAGES = [
  { file: 'single_person_01.jpg', label: 'One person (low light)', expectedPeople: 1, description: 'One person, indoor, dim lighting' },
  { file: 'two_people_01.jpg', label: 'Two people', expectedPeople: 2, description: 'Two people, small group' },
  { file: 'two_people_02.jpg', label: 'Two people (outdoor)', expectedPeople: 2, description: 'Two people, outdoor scene' },
  { file: 'small_group_03.jpg', label: 'Three people', expectedPeople: 3, description: 'Three people, partially occluded' },
  { file: 'crowd_13_a.jpg', label: 'Crowd of 13', expectedPeople: 13, description: 'Dense crowd, many small people' },
  { file: 'crowd_13_b.jpg', label: 'Crowd of 13 (market)', expectedPeople: 13, description: 'Crowd scene with heavy occlusion' },
  { file: 'crowd_13_c.jpg', label: 'Crowd of 13 (street)', expectedPeople: 13, description: 'Street crowd, mixed scales' },
  { file: 'no_people_01.jpg', label: 'No people (interior)', expectedPeople: 0, description: 'Room with furniture only' },
  { file: 'no_people_02.jpg', label: 'No people (animals)', expectedPeople: 0, description: 'Animals only - false-positive check' },
  { file: 'no_people_03.jpg', label: 'No people (objects)', expectedPeople: 0, description: 'Object scene, no humans' },
  { file: 'no_people_04.jpg', label: 'No people (pets)', expectedPeople: 0, description: 'Pets on furniture, no humans' },
  { file: 'no_people_05.jpg', label: 'No people (still life)', expectedPeople: 0, description: 'Still life, no humans' },
];

export const SAMPLES_WITH_PEOPLE = SAMPLE_IMAGES.filter((s) => s.expectedPeople > 0);
export default SAMPLE_IMAGES;
