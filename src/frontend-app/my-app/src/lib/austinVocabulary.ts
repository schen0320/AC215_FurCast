// src/lib/austinVocabulary.ts
// GENERATED from results/austin_los/austin_current_competing/feature_names.json
// (one-hot categories of the fitted Cox preprocessor, contract §4.2). Do not edit by hand.
// Values not listed here are accepted but encoded as "infrequent" by the model.
// The lgbm preprocessor (GCS, run dgc7360k) was not available locally (contract T8).

export const INTAKE_TYPES = ["ACO - Impound", "ACO - Owner Surrender", "Abandoned", "Agency", "Ambulance", "Community Animal - Program", "Owner Surrender", "Returns", "Shelter Offspring", "Stray"] as const;

export const INTAKE_CONDITIONS = ["Injured", "Neonate", "Normal", "Sick"] as const;

export const SEXES_AT_INTAKE = ["Female", "Male", "Unknown"] as const;

export const BREEDS_AT_INTAKE = ["American Bulldog", "American Pit Bull Terrier", "American Staffordshire Terrier", "Anatolian Shepherd", "Australian Cattle Dog", "Beagle", "Border Collie", "Boxer", "Catahoula Leopard Dog", "Chihuahua - Long-hair", "Chihuahua - Smooth", "Domestic Long Hair", "Domestic Medium Hair", "Domestic Shorthair", "French Bulldog", "German Shepherd", "Great Pyrenees", "Jack Russell Terrier", "Labrador Retriever", "Pointer", "Poodle - Miniature", "Rottweiler", "Schnauzer - Miniature", "Shepherd", "Shih Tzu", "Siamese", "Siberian Husky", "Yorkshire Terrier"] as const;

export const COLORS_AT_INTAKE = ["BLUE TABBY", "Black", "Black Brindle", "Blue", "Blue Merle", "Blue Ticked", "Brindle", "Brown", "Brown Brindle", "Brown Tabby", "Buff", "Calico", "Chocolate", "Cream", "Cream Ginger Tabby", "Fawn", "Flame Point", "Grey", "Grey Tabby", "Lilac Point", "Orange", "Orange Tabby", "Red", "Seal Point", "Tan", "Torbie", "Tortoiseshell", "Tri Color", "White"] as const;
