// src/mocks/fixtures/breed.ts
// GENERATED — real breed-model outputs (top 3), copied verbatim from
//   docs/reports/breed_identification/external_commons_v1/predictions.json
// (`sourceId` = the `id` field there). These are outputs for Wikimedia Commons evaluation images,
// NOT for the photos used in mock mode; they are mock FIXTURES used only to exercise the UI.

export interface BreedFixture { sourceId: number; expectedBreed: string; predictions: { breed: string; probability: number }[] }

export const BREED_FIXTURE_SOURCE = "docs/reports/breed_identification/external_commons_v1/predictions.json";

export const BREED_FIXTURES: BreedFixture[] = [
  {
    "sourceId": 13,
    "expectedBreed": "beagle",
    "predictions": [
      {
        "breed": "beagle",
        "probability": 0.9644688963890076
      },
      {
        "breed": "german_shorthaired",
        "probability": 0.009985912591218948
      },
      {
        "breed": "shiba_inu",
        "probability": 0.003997800871729851
      }
    ]
  },
  {
    "sourceId": 52,
    "expectedBreed": "boxer",
    "predictions": [
      {
        "breed": "boxer",
        "probability": 0.9442272186279297
      },
      {
        "breed": "american_bulldog",
        "probability": 0.041206665337085724
      },
      {
        "breed": "saint_bernard",
        "probability": 0.010050374083220959
      }
    ]
  },
  {
    "sourceId": 67,
    "expectedBreed": "great_pyrenees",
    "predictions": [
      {
        "breed": "great_pyrenees",
        "probability": 0.9879305362701416
      },
      {
        "breed": "leonberger",
        "probability": 0.00717122619971633
      },
      {
        "breed": "saint_bernard",
        "probability": 0.0010710255010053515
      }
    ]
  },
  {
    "sourceId": 31,
    "expectedBreed": "american_pit_bull_terrier",
    "predictions": [
      {
        "breed": "american_pit_bull_terrier",
        "probability": 0.5746219158172607
      },
      {
        "breed": "staffordshire_bull_terrier",
        "probability": 0.288156121969223
      },
      {
        "breed": "american_bulldog",
        "probability": 0.030746472999453545
      }
    ]
  },
  {
    "sourceId": 30,
    "expectedBreed": "american_pit_bull_terrier",
    "predictions": [
      {
        "breed": "staffordshire_bull_terrier",
        "probability": 0.478475421667099
      },
      {
        "breed": "american_pit_bull_terrier",
        "probability": 0.41316449642181396
      },
      {
        "breed": "american_bulldog",
        "probability": 0.09630610793828964
      }
    ]
  },
  {
    "sourceId": 20,
    "expectedBreed": "samoyed",
    "predictions": [
      {
        "breed": "samoyed",
        "probability": 0.2860252559185028
      },
      {
        "breed": "great_pyrenees",
        "probability": 0.135832741856575
      },
      {
        "breed": "american_bulldog",
        "probability": 0.07453076541423798
      }
    ]
  },
  {
    "sourceId": 1,
    "expectedBreed": "Maine_Coon",
    "predictions": [
      {
        "breed": "Maine_Coon",
        "probability": 0.790773332118988
      },
      {
        "breed": "Bengal",
        "probability": 0.10156187415122986
      },
      {
        "breed": "Ragdoll",
        "probability": 0.015961628407239914
      }
    ]
  },
  {
    "sourceId": 7,
    "expectedBreed": "Siamese",
    "predictions": [
      {
        "breed": "Siamese",
        "probability": 0.9207658767700195
      },
      {
        "breed": "Sphynx",
        "probability": 0.017869386821985245
      },
      {
        "breed": "Birman",
        "probability": 0.015585296787321568
      }
    ]
  }
];
