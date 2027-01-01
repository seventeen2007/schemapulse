# SchemaPulse compatibility report

Direction: request (old accepted inputs remain accepted).

breaking: 2 | compatible: 2 | ambiguous: 1

- **COMPATIBLE** (optional-property-added) /properties/coupon: New optional property is accepted.
- **BREAKING** (scalar-domain-narrowed) /properties/delivery: New string scalar domain rejects at least one previously valid string value.
- **BREAKING** (property-required) /properties/items/items/properties/notes: Previously optional property is now required.
- **AMBIGUOUS** (annotation-changed) /properties/items/items/properties/sku/description: description annotation changed; review semantic intent.
- **COMPATIBLE** (scalar-domain-expanded) /properties/quantity: New number scalar domain accepts all previous values and more.
