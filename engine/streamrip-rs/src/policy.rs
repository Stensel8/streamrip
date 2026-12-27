//! One HTTP status, and what it means for the request that got it.
//!
//! Three outcomes are enough for this crate: `Ok`, `Empty` (200 with nothing
//! in it — the key side's way of saying "not now"), and `Transient` (retry) or
//! `Permanent` (do not). Pure functions, no clock, no I/O: every branch is a
//! test.

/// What an answer means for the policy.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Outcome {
    Ok,
    Quota { retry_after: Option<u64> },
    Auth,
    Transient,
    Permanent,
    Empty,
}

/// Classify an HTTP status plus the length of the body.
///
/// `status == 0` means: there has been no answer (curl error, timeout).
pub fn classify(status: u16, body_len: usize) -> Outcome {
    match status {
        0 => Outcome::Transient,
        200..=299 if body_len == 0 => Outcome::Empty,
        200..=299 => Outcome::Ok,
        401 | 403 => Outcome::Auth,
        408 => Outcome::Transient,
        429 => Outcome::Quota { retry_after: None },
        500..=599 => Outcome::Transient,
        _ => Outcome::Permanent,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn status_codes_map_to_the_right_outcome() {
        assert_eq!(classify(200, 10), Outcome::Ok);
        assert_eq!(classify(200, 0), Outcome::Empty);
        assert_eq!(classify(204, 0), Outcome::Empty);
        assert_eq!(classify(401, 0), Outcome::Auth);
        assert_eq!(classify(403, 0), Outcome::Auth);
        assert_eq!(classify(408, 0), Outcome::Transient);
        assert_eq!(classify(429, 0), Outcome::Quota { retry_after: None });
        assert_eq!(classify(500, 9), Outcome::Transient);
        assert_eq!(classify(503, 9), Outcome::Transient);
        assert_eq!(classify(404, 3), Outcome::Permanent);
        assert_eq!(classify(400, 3), Outcome::Permanent);
        assert_eq!(classify(0, 0), Outcome::Transient, "no answer = network");
    }
}
