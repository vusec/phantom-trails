OUTPUT_ARCH( "riscv" )

SECTIONS
{
  . = 0x0;
  .text.init : { *(.text.init) }
  . = ALIGN(0x1000);
  .s_data : { *(.s_data) }
  . = ALIGN(0x1000);
  .table1 : { *(.table1) }
  . = ALIGN(0x1000);
  .table2 : { *(.table2) }
  . = ALIGN(0x1000);
  .table3 : { *(.table3) }
  . = ALIGN(0x1000);
  .text.user : { *(.text.user) }
  _end = .;
}
