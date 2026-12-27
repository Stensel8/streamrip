//! Dump the 744-byte state for a record, so it can be compared byte for byte
//! with another implementation's context.
fn hex(s: &str) -> Vec<u8> {
    (0..s.len() / 2)
        .map(|i| u8::from_str_radix(&s[i * 2..i * 2 + 2], 16).unwrap())
        .collect()
}

fn main() {
    let input = hex(&std::env::args().nth(1).expect("record hex"));
    match streamrip_rs::state::expand_input(&input) {
        Ok(state) => println!("{}", streamrip_rs::hex(&state)),
        Err(e) => println!("error {e}"),
    }
}
