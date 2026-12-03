// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import "@openzeppelin/contracts/access/Ownable.sol";

/**
 * Memecoin ERC-20 with optional taxes and max transaction.
 * Educational template. Audit before deployment.
 */
contract {name} is ERC20, Ownable {{
    uint256 public buyTaxBps = {buy_tax_bps};   // basis points
    uint256 public sellTaxBps = {sell_tax_bps};
    uint256 public maxTxAmount = {max_tx};
    address public taxWallet = {tax_wallet};

    bool public tradingEnabled = false;

    constructor() ERC20("{name}", "{symbol}") Ownable(msg.sender) {{
        _mint(msg.sender, {supply} * 10 ** decimals());
    }}

    function enableTrading() external onlyOwner {{
        tradingEnabled = true;
    }}

    function _update(address from, address to, uint256 amount) internal override {{
        if (!tradingEnabled && from != owner() && to != owner()) {{
            revert("Trading not enabled");
        }}
        if (maxTxAmount > 0 && amount > maxTxAmount) {{
            revert("Exceeds max tx");
        }}
        super._update(from, to, amount);
    }}

    // NOTE: tax logic omitted for clarity; implement in _update if needed.
    // Keep taxes capped and transparent.
}}