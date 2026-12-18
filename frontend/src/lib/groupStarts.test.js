import { groupStarts } from "./groupStarts";

test("jede Gruppe beginnt hinter der vorigen", () => {
  expect(groupStarts([2, 3, 1])).toEqual([0, 2, 5]);
});

test("leere Gruppen nehmen keinen Platz ein, der Anfang ist wählbar", () => {
  expect(groupStarts([0, 2, 0, 1], 1)).toEqual([1, 1, 3, 3]);
  expect(groupStarts([])).toEqual([]);
});
