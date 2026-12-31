//! Federation-2569 conformance cases from /home/prab/Documents/bloodruk/RULES.md.

use makruk_engine::board::{make_sq, uci_to_move, Board, Color, Kind};
use makruk_engine::counting::{CountingState, CountingType, RulesProfile};
use makruk_engine::game::{perft, Game, Outcome};

fn mov(game: &Game, uci: &str) -> makruk_engine::board::Move {
    uci_to_move(uci).unwrap_or_else(|| panic!("bad uci {uci} in {}", game.fen()))
}

fn play(game: &mut Game, uci: &str) {
    let mv = mov(game, uci);
    assert!(game.is_legal(mv), "{uci} should be legal in {}", game.fen());
    game.do_move(mv);
}

fn fed_game(fen: &str, counting: CountingState) -> Game {
    let (board, turn) = Board::parse_position(fen).unwrap();
    let mut game = Game::from_parts_with_profile(board, turn, RulesProfile::Federation2569);
    game.set_counting(Some(counting));
    game
}

fn board_honor(count: u16, counting_color: Color) -> CountingState {
    CountingState {
        active: true,
        kind: CountingType::BoardHonor,
        counting_color,
        stronger_color: counting_color.other(),
        current_count: count,
        start_count: 0,
        limit: 128,
        final_attack_pending: false,
    }
}

fn pieces_honor(count: u16, limit: u16, counting_color: Color, pending: bool) -> CountingState {
    CountingState {
        active: true,
        kind: CountingType::PiecesHonor,
        counting_color,
        stronger_color: counting_color.other(),
        current_count: count,
        start_count: count,
        limit,
        final_attack_pending: pending,
    }
}

#[test]
fn t01_startpos_perft() {
    let game = Game::from_fen(makruk_engine::board::STARTPOS_FEN).unwrap();
    assert_eq!(perft(&mut game.clone(), 1), 23);
    assert_eq!(perft(&mut game.clone(), 2), 529);
    assert_eq!(perft(&mut game.clone(), 3), 12012);
}

#[test]
fn t02_promotion_starts_pieces_honor() {
    let mut game = Game::from_fen("4k3/8/8/4P3/8/8/8/4K3 w").unwrap();
    play(&mut game, "e5e6");
    assert_eq!(game.board.squares[make_sq(5, 4) as usize].map(|p| p.kind), Some(Kind::PM));
    let c = game.counting.expect("pieces honor starts after last bia promotes");
    assert_eq!(c.kind, CountingType::PiecesHonor);
    assert_eq!(c.counting_color, Color::Black);
    assert_eq!(c.current_count, 3);
    assert_eq!(c.limit, 64);
}

#[test]
fn t03_stalemate() {
    let game = Game::from_fen("k7/2K5/1M6/8/8/8/8/8 b").unwrap();
    assert_eq!(game.outcome, Outcome::Stalemate);
}

#[test]
fn t04_bare_kings() {
    let game = Game::from_fen("8/8/4k3/8/8/8/8/4K3 w").unwrap();
    assert_eq!(game.outcome, Outcome::InsufficientMaterial);
}

#[test]
fn t05_equal_material_board_honor_starts() {
    let game = Game::from_fen("4k3/r7/8/8/8/8/R7/3K4 w").unwrap();
    let c = game.counting.expect("equal material still starts board honor");
    assert_eq!(c.kind, CountingType::BoardHonor);
    assert!(c.active);
    assert_eq!(c.limit, 128);
    assert_eq!(c.current_count, 0);
}

#[test]
fn t06_last_bia_capture_counts_ply_one() {
    let mut game = Game::from_fen("4k1n1/8/8/8/p7/8/8/R2K4 w").unwrap();
    play(&mut game, "a1a4");
    let c = game.counting.expect("board honor after last bia capture");
    assert_eq!(c.kind, CountingType::BoardHonor);
    assert_eq!(c.current_count, 1);
}

#[test]
fn t07_material_flip_does_not_restart_board_count() {
    let mut game = fed_game("r3k3/8/8/8/R7/8/2M5/3K4 b", board_honor(60, Color::White));
    play(&mut game, "a8a4");
    let c = game.counting.expect("board honor continues");
    assert_eq!(c.kind, CountingType::BoardHonor);
    assert_eq!(c.current_count, 61);
}

#[test]
fn t08_board_count_128_draws() {
    let mut game = fed_game("7k/8/6K1/8/8/8/8/R6n w", board_honor(127, Color::Black));
    play(&mut game, "a1a2");
    assert_eq!(game.outcome, Outcome::CountingDraw);
}

#[test]
fn t09_board_count_126_switches_to_pieces_honor() {
    let mut game = fed_game("7k/8/6K1/8/8/8/8/R6n w", board_honor(125, Color::Black));
    play(&mut game, "a1h1");
    let c = game.counting.expect("pieces honor after capture");
    assert_eq!(c.kind, CountingType::PiecesHonor);
    assert_eq!(c.counting_color, Color::Black);
    assert_eq!(c.stronger_color, Color::White);
    assert_eq!(c.current_count, 3);
    assert_eq!(c.limit, 16);
}

#[test]
fn t10_board_count_127_with_bare_capture_draws() {
    let mut game = fed_game("7k/8/6K1/8/8/8/8/R6n w", board_honor(126, Color::Black));
    play(&mut game, "a1h1");
    assert_eq!(game.outcome, Outcome::CountingDraw);
}

#[test]
fn t11_bare_khuns_last_bia_capture_counts_as_first_number() {
    let mut game = Game::from_fen("8/8/8/3k4/4P3/8/8/R2K4 b").unwrap();
    play(&mut game, "d5e4");
    let c = game.counting.expect("pieces honor after bare khun captures bia");
    assert_eq!(c.kind, CountingType::PiecesHonor);
    assert_eq!(c.counting_color, Color::Black);
    assert_eq!(c.current_count, 4);
    assert_eq!(c.limit, 16);
}

#[test]
fn t12_immediate_draw_when_n_plus_one_exceeds_limit() {
    let mut game = Game::from_fen("8/8/8/3k4/4P3/8/8/RNSKMSNR b").unwrap();
    play(&mut game, "d5e4");
    assert_eq!(game.outcome, Outcome::CountingDraw);
}

#[test]
fn t13_capture_does_not_change_pieces_honor_limit() {
    let mut game = fed_game(
        "8/8/8/3Rk3/8/8/8/4K2R b",
        pieces_honor(3, 8, Color::Black, false),
    );
    play(&mut game, "e5d5");
    let c = game.counting.expect("pieces honor continues");
    assert_eq!(c.kind, CountingType::PiecesHonor);
    assert_eq!(c.current_count, 4);
    assert_eq!(c.limit, 8);
}

#[test]
fn t14_final_attack_mate_wins_other_move_draws() {
    let fen = "7k/R7/8/8/8/2N5/8/1R1K4 w";
    let mut mate = fed_game(fen, pieces_honor(16, 16, Color::Black, true));
    play(&mut mate, "b1b8");
    assert_eq!(mate.outcome, Outcome::Checkmate { winner: Color::White });

    let mut miss = fed_game(fen, pieces_honor(16, 16, Color::Black, true));
    play(&mut miss, "b1b2");
    assert_eq!(miss.outcome, Outcome::CountingDraw);
}

#[test]
fn t15_threefold_repetition_draws() {
    let mut game = Game::from_fen("4k3/8/8/8/8/8/8/R3K3 w").unwrap();
    for uci in [
        "a1a2", "e8e7", "a2a1", "e7e8", "a1a2", "e8e7", "a2a1", "e7e8",
    ] {
        play(&mut game, uci);
    }
    assert_eq!(game.outcome, Outcome::RepetitionDraw);
}

#[test]
fn t17_promoted_bia_fen_is_parsed_as_met_like() {
    let game = Game::from_fen("4k3/8/8/8/8/8/8/R3K2F b").unwrap();
    assert_eq!(game.board.squares[make_sq(0, 7) as usize].map(|p| p.kind), Some(Kind::PM));
}

#[test]
fn t18_promotion_uci_output_carries_m() {
    let game = Game::from_fen("4k3/8/8/4P3/8/8/8/4K3 w").unwrap();
    let mv = mov(&game, "e5e6m");
    assert_eq!(makruk_engine::board::move_to_uci_prom(&game.board, mv), "e5e6m");
}

#[test]
fn t19_one_khon_two_ma_uses_smallest_limit_32() {
    let game = Game::from_fen("4k3/8/8/8/8/8/8/1NSKN3 b").unwrap();
    let c = game.counting.expect("pieces honor");
    assert_eq!(c.kind, CountingType::PiecesHonor);
    assert_eq!(c.limit, 32);
    assert_eq!(c.current_count, 5);
}
