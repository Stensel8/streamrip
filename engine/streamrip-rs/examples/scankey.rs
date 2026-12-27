//! Look for a constant 16-byte key in a memory image that turns one obfuscated
//! key into the other, with the cipher this project already has.
//!
//!     scankey <image> <obf-hex> <want-hex> [stride]
//!
//! The test is "obf XOR keystream(key, 0) == want": the forward direction of
//! `modern`, which is all this program needs. Every window of the image is
//! tried; a hit is printed with its offset and the key.

use streamrip_rs::modern;

fn hex(s: &str) -> Vec<u8> {
    (0..s.len() / 2)
        .map(|i| u8::from_str_radix(&s[i * 2..i * 2 + 2], 16).unwrap())
        .collect()
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let image = std::fs::read(&args[0]).expect("image");
    let obf = hex(&args[1]);
    let want = hex(&args[2]);
    let stride: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(16);
    let mut tried = 0u64;
    let start = std::time::Instant::now();
    let mut off = 0;
    while off + modern::KEY_LEN <= image.len() {
        let key: [u8; modern::KEY_LEN] = image[off..off + modern::KEY_LEN].try_into().unwrap();
        let state = modern::expand_key(&key);
        let block = modern::keystream(&state, 0, 1);
        if block[..16]
            .iter()
            .zip(obf.iter().zip(want.iter()))
            .all(|(k, (o, w))| k ^ o == *w)
        {
            println!(
                "MATCH off {off:#x} key {} after {tried} windows ({:.1}s)",
                streamrip_rs::hex(&key),
                start.elapsed().as_secs_f64()
            );
        }
        off += stride;
        tried += 1;
    }
    println!(
        "done: {tried} windows, {:.1}s",
        start.elapsed().as_secs_f64()
    );
}
