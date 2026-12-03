"""Smart contract generator (templates)."""

import os

TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "templates")


def _load(name):
    with open(os.path.join(TEMPLATE_DIR, name)) as f:
        return f.read()


def generate_erc20(name, symbol, supply, buy_tax_pct=0, sell_tax_pct=0, max_tx_pct=100, tax_wallet="address(0)"):
    tpl = _load("erc20_memecoin.sol")
    buy_bps = int(buy_tax_pct * 100)
    sell_bps = int(sell_tax_pct * 100)
    max_tx = int(supply * (max_tx_pct / 100.0)) if max_tx_pct < 100 else 0
    return tpl.format(
        name=name, symbol=symbol, supply=supply,
        buy_tax_bps=buy_bps, sell_tax_bps=sell_bps,
        max_tx=max_tx, tax_wallet=tax_wallet,
    )


def generate_spl_rust(name, symbol, supply, decimals=9):
    return f'''// Solana SPL token (Anchor) - educational template
use anchor_lang::prelude::*;
use anchor_spl::token::{{self, Mint, Token, TokenAccount}};

#[program]
pub mod {symbol.lower()}_token {{
    use super::*;
    pub fn initialize(ctx: Context<Initialize>, supply: u64) -> Result<()> {{
        // mint initial supply to authority
        token::mint_to(
            CpiContext::new(
                ctx.accounts.token_program.to_account_info(),
                token::MintTo {{
                    mint: ctx.accounts.mint.to_account_info(),
                    to: ctx.accounts.token_account.to_account_info(),
                    authority: ctx.accounts.authority.to_account_info(),
                }},
            ),
            supply,
        )?;
        Ok(())
    }}
}}

#[derive(Accounts)]
pub struct Initialize<'info> {{
    #[account(mut)]
    pub mint: Account<'info, Mint>,
    #[account(mut)]
    pub token_account: Account<'info, TokenAccount>,
    pub authority: Signer<'info>,
    pub token_program: Program<'info, Token>,
}}
// NOTE: Add bonding curve / tax logic separately. Audit before deploy.
'''


def generate_liquidity_templates() -> str:
    return (
        "Liquidity pool templates:\n"
        "  - Uniswap V2: factory.createPair(token, WETH); router.addLiquidityETH(...)\n"
        "  - Uniswap V3: NonfungiblePositionManager.mint(...) concentrated liquidity\n"
        "  - Raydium (Solana): create pool via Raydium SDK; add liquidity\n"
        "  - Orca (Solana): whirlpool create + add liquidity\n"
        "Always lock LP tokens or burn them; publish proof."
    )