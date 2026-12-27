//! Expand a 24-byte record to a state, take its keystream, and show what it
//! turns the first bytes of an object into: the shortest way to ask "does this
//! record open this file".
//!
//!     stateks <record-hex> <ciphertext-file> [bytes]

fn hex(s: &str) -> Vec<u8> {
    (0..s.len() / 2)
        .map(|i| u8::from_str_radix(&s[i * 2..i * 2 + 2], 16).unwrap())
        .collect()
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let record = hex(&args[0]);
    let ct = std::fs::read(&args[1]).expect("ciphertext");
    let n: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(16);
    let state = streamrip_rs::state::expand_input(&record).expect("expand");
    let stream = streamrip_rs::keystream::bytes_from_state(&state, n).expect("keystream");
    let plain: Vec<u8> = stream
        .iter()
        .zip(ct.iter())
        .take(n)
        .map(|(k, c)| k ^ c)
        .collect();
    println!("state  {}", streamrip_rs::hex(&state[..16]));
    println!(
        "plain  {}  {:?}",
        streamrip_rs::hex(&plain),
        String::from_utf8_lossy(&plain[..4.min(plain.len())])
    );
}
